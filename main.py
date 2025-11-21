import os
import json
import logging
import asyncio
from typing import Dict, Any, List, Optional, Tuple

import httpx
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, status
from pydantic import BaseModel
from dotenv import load_dotenv
import uvicorn

# Importez la fonction de démarrage et l'instance de l'application FastAPI du client bridge.
# Le chemin d'importation doit correspondre à votre structure de répertoire.
try:
    from a2a_codegen_agent.codegen_client import start_client_bridge_server, app as bridge_app, bridge_server
except ImportError as e:
    logging.getLogger(__name__).critical(f"Host Agent cannot import codegen_client: {e}. Ensure a2a_codegen_agent is correctly placed and named.")
    # Si cette importation échoue, le Host Agent ne pourra pas communiquer avec le CodeGen Agent.
    # Vous pouvez décider de planter l'application ou de logguer une erreur critique.
    raise

from agent_registry import get_agent_url
from llm_provider import LLMProvider
from context_manager import ContextManager


# Charger les variables d'environnement depuis le fichier .env
load_dotenv()

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - [HostAgent] %(message)s')
logger = logging.getLogger(__name__)

app = FastAPI(
    title="A2A Host Agent",
    description="Orchestrateur multi-agents pour la génération de code via une extension VS Code.",
    version="0.8.0" # Mis à jour si nécessaire
)

# Initialisation critique de LLMProvider pour l'orchestration principale
try:
    # Utilisez le nom de modèle que vous avez identifié.
    llm_provider = LLMProvider(model_name="models/gemini-pro-latest")
    logger.info("Host Agent LLMProvider initialized successfully with model: models/gemini-pro-latest")
except ValueError as e:
    logger.critical(f"Host Agent will not function: LLM initialization failed: {e}", exc_info=True)
    llm_provider = None
except Exception as e:
    logger.critical(f"An unexpected error occurred during LLMProvider initialization: {e}", exc_info=True)
    llm_provider = None

# Instanciation de votre ContextManager personnalisé
context_manager = ContextManager()


# Pydantic model pour la requête HTTP du prompt (utilisé pour /process_prompt, non par l'extension)
class PromptRequest(BaseModel):
    prompt: str
    session_id: Optional[str] = "static_postman_session"

# Si vous voulez un endpoint de santé simple, vous pouvez en ajouter un :
@app.get("/health")
async def health_check():
    return {"status": "ok", "message": "Host Agent is running."}


# Gestionnaire d'événement au démarrage de l'application Host Agent
@app.on_event("startup")
async def startup_event():
    logger.info("Host Agent starting up...")
    # Port sur lequel le client bridge doit écouter (celui de votre 'server.py')
    BRIDGE_CLIENT_PORT = 8006
    # Lance le serveur du client bridge en tâche de fond.
    asyncio.create_task(start_client_bridge_server(port=BRIDGE_CLIENT_PORT))
    logger.info(f"A2A CodeGen Local Client (bridge) startup initiated as background task on port {BRIDGE_CLIENT_PORT}.")

# Gestionnaire d'événement à l'arrêt de l'application Host Agent
@app.on_event("shutdown")
async def shutdown_event():
    logger.info("Host Agent shutting down...")
    if bridge_server:
        logger.info("Attempting to shut down A2A CodeGen Local Client (bridge)...")
        bridge_server.should_exit = True
        await asyncio.sleep(1) # Donne un court délai
        logger.info("A2A CodeGen Local Client (bridge) shutdown signal sent.")


@app.websocket("/ws/{session_id}")
async def websocket_endpoint(websocket: WebSocket, session_id: str):
    await websocket.accept()
    logger.info(f"WebSocket connected for session: {session_id}")

    try:
        session_context = context_manager.get_context(session_id)
        if session_context["conversation_history"]:
            # Envoyer l'historique précédent au client (extension)
            await websocket.send_text(json.dumps({"command": "addMessage", "role": "system", "text": "--- Votre historique de conversation précédent ---"}))
            for msg in session_context["conversation_history"]:
                role_label = "Vous" if msg["role"] == "user" else "Agent"
                content_to_display = msg['content']
                if msg["role"] == "assistant" and content_to_display.startswith('--- Task Complete ---'):
                    content_to_display = content_to_display.replace('--- Task Complete ---', 'Tâche précédemment complétée.')
                
                await websocket.send_text(json.dumps({"command": "addMessage", "role": msg["role"], "text": f"{role_label}: {content_to_display}"}))
            await websocket.send_text(json.dumps({"command": "addMessage", "role": "system", "text": "--- Fin de l'historique. Nouvelle interaction ---"}))


        while True:
            user_prompt = await websocket.receive_text()
            logger.info(f"Received prompt from {session_id} (WebSocket): {user_prompt}")
            context_manager.add_message_to_history(session_id, "user", user_prompt)
            
            # Envoyer un message de statut à l'extension
            await websocket.send_text(json.dumps({"command": "addMessage", "role": "system", "text": "Host Agent received your prompt. Analyzing..."}))

            current_intermediate_results: Dict[str, Any] = {}
            context_manager.clear_intermediate_results(session_id)

            await process_prompt_and_stream_response(websocket, user_prompt, session_id, current_intermediate_results)

    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected for session: {session_id}")
    except Exception as e:
        logger.exception(f"WebSocket error for session {session_id}: {e}")
        error_msg = f"Une erreur interne est survenue: {e}"
        # Envoyer une erreur à l'extension
        await websocket.send_text(json.dumps({"command": "addMessage", "role": "error", "text": error_msg}))
    finally:
        context_manager.clear_session(session_id)
        logger.info(f"Session {session_id} context cleared.")


# Endpoint HTTP pour des tests ou d'autres usages (l'extension utilise le WebSocket)
@app.post("/process_prompt")
async def process_prompt_http(request: PromptRequest):
    """
    Endpoint HTTP pour traiter un prompt utilisateur et retourner une réponse JSON complète.
    Utile pour les tests avec des outils comme Postman, mais non utilisé par l'extension.
    """
    session_id = request.session_id
    user_prompt = request.prompt
    logger.info(f"Received prompt from {session_id} (HTTP): {user_prompt}")

    context_manager.clear_session(session_id)
    current_intermediate_results: Dict[str, Any] = {}

    context_manager.add_message_to_history(session_id, "user", user_prompt)

    try:
        final_response_message, generated_files = await process_prompt_and_collect_response(user_prompt, session_id, current_intermediate_results)

        context_manager.add_message_to_history(session_id, "agent", final_response_message)

        return {
            "session_id": session_id,
            "prompt": user_prompt,
            "response": final_response_message,
            "generated_files": [f for f in generated_files], # generated_files est déjà une liste de dict
            "full_context_snapshot": context_manager.get_context(session_id)
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"An error occurred in Host Agent processing for {session_id} (HTTP): {e}")
        error_msg = f"An internal server error occurred: {e}"
        context_manager.add_message_to_history(session_id, "agent", error_msg)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail={"message": error_msg, "prompt": user_prompt})


async def process_prompt_and_stream_response(websocket: WebSocket, user_prompt: str, session_id: str, intermediate_results: Dict[str, Any]):
    """
    Gère le traitement du prompt principal et diffuse les mises à jour via WebSocket à l'extension.
    """
    if llm_provider is None:
        error_msg = "Host Agent n'est pas entièrement fonctionnel : le fournisseur LLM n'a pas pu s'initialiser. Vérifiez les logs du serveur."
        await websocket.send_text(json.dumps({"command": "addMessage", "role": "error", "text": error_msg}))
        context_manager.add_message_to_history(session_id, "agent", error_msg)
        return

    try:
        # Envoi d'un message de statut à l'extension
        await websocket.send_text(json.dumps({"command": "addMessage", "role": "system", "text": "Host Agent est en train de déterminer le plan d'action..."}))
        action_plan_response = await llm_provider.determine_action_plan(user_prompt, session_id)

        if "error" in action_plan_response:
            error_msg = f"Erreur lors de la détermination du plan d'action: {action_plan_response['error']}. Sortie LLM brute: {action_plan_response.get('raw_response')}"
            await websocket.send_text(json.dumps({"command": "addMessage", "role": "error", "text": error_msg}))
            context_manager.add_message_to_history(session_id, "agent", error_msg)
            return

        if "response" in action_plan_response:
            await websocket.send_text(json.dumps({"command": "addMessage", "role": "assistant", "text": action_plan_response["response"]}))
            context_manager.add_message_to_history(session_id, "agent", action_plan_response["response"])
            return

        action_plan: List[Dict[str, Any]] = action_plan_response.get("action_plan", [])

        if not action_plan:
            response_text = "Host Agent n'a pas pu déterminer de plan d'action clair à partir de votre prompt. Veuillez reformuler."
            await websocket.send_text(json.dumps({"command": "addMessage", "role": "system", "text": response_text}))
            context_manager.add_message_to_history(session_id, "agent", response_text)
            return

        agent_results: Dict[str, Any] = {}

        for i, action in enumerate(action_plan):
            agent_name = action.get("agent")
            parameters = action.get("parameters", {})
            output_key = action.get("output_key", f"step_{i}_output")

            if not agent_name:
                await websocket.send_text(json.dumps({"command": "addMessage", "role": "system", "text": f"Ignorer l'action {i} : le champ 'agent' est manquant dans le plan d'action."}))
                continue

            await websocket.send_text(json.dumps({"command": "addMessage", "role": "system", "text": f"Host Agent est en train d'appeler '{agent_name}' pour l'action '{output_key}'..."}))
            logger.info(f"Preparing to call {agent_name} with params: {parameters}")

            resolved_parameters = replace_placeholders(parameters, intermediate_results)
            logger.info(f"Resolved parameters for {agent_name}: {resolved_parameters}")

            if agent_name == "a2a_codegen_agent":
                try:
                    local_client_bridge_url = get_agent_url(agent_name)
                    logger.info(f"Calling A2A CodeGen Local Client (HTTP POST) at: {local_client_bridge_url}")
                    await websocket.send_text(json.dumps({"command": "addMessage", "role": "system", "text": f"Host Agent appelle le client local du générateur de code..."}))

                    codegen_request_payload = {
                        "task_id": session_id,
                        "prompt": resolved_parameters.get("prompt", user_prompt),
                        "project_name": resolved_parameters.get("project_name", "my-generated-project"),
                        "language_framework": resolved_parameters.get("language_framework", "any"),
                        "context": resolved_parameters.get("context")
                    }

                    if not codegen_request_payload["prompt"]:
                         raise ValueError("Le prompt final pour l'appel de l'agent de génération de code est vide après résolution.")


                    async with httpx.AsyncClient(timeout=600.0) as client:
                        local_client_response = await client.post(
                            local_client_bridge_url,
                            json=codegen_request_payload
                        )
                        local_client_response.raise_for_status()

                    codegen_agent_aggregated_response = local_client_response.json()
                    logger.info(f"Response from A2A CodeGen Local Client (status): {codegen_agent_aggregated_response.get('status')}")

                    if codegen_agent_aggregated_response.get("status") == "success":
                        agent_results[output_key] = codegen_agent_aggregated_response
                        intermediate_results[output_key] = codegen_agent_aggregated_response
                        context_manager.update_intermediate_results(session_id, output_key, codegen_agent_aggregated_response)

                        for file_data in codegen_agent_aggregated_response.get("files", []):
                            # Envoyer les fichiers au client (extension) dans le format attendu par extension.ts
                            await websocket.send_text(json.dumps({
                                "command": "addFileContent", # <<< COMMANDE SPÉCIFIQUE POUR LES FICHIERS
                                "filename": file_data["path"],
                                "content": file_data["content"]
                            }))
                            context_manager.add_file_to_context(session_id, file_data["path"], file_data["content"])
                            await asyncio.sleep(0.01)

                        await websocket.send_text(json.dumps({
                            "command": "addMessage", "role": "system", "text": f"Agent de génération de code : {codegen_agent_aggregated_response.get('explanation', 'Génération terminée.')}"
                        }))

                    else:
                        error_msg = f"Erreur du client local du générateur de code : {codegen_agent_aggregated_response.get('explanation', 'Erreur inconnue.')} - Détails : {codegen_agent_aggregated_response.get('error_details', 'N/A')}"
                        logger.error(error_msg)
                        await websocket.send_text(json.dumps({"command": "addMessage", "role": "error", "text": error_msg}))
                        agent_results[output_key] = {"error": error_msg}


                except httpx.HTTPStatusError as e:
                    error_detail = f"Le client local du générateur de code a échoué avec une erreur HTTP {e.response.status_code} : {e.response.text}"
                    await websocket.send_text(json.dumps({"command": "addMessage", "role": "error", "text": error_detail}))
                    logger.error(error_detail, exc_info=True)
                    agent_results[output_key] = {"error": error_detail}
                except httpx.RequestError as e:
                    error_detail = f"Erreur réseau : impossible de se connecter au client local du générateur de code à {local_client_bridge_url}. Est-il en cours d'exécution sur http://localhost:8006 ?"
                    await websocket.send_text(json.dumps({"command": "addMessage", "role": "error", "text": error_detail}))
                    logger.error(error_detail, exc_info=True)
                    agent_results[output_key] = {"error": error_detail}
                except ValueError as ve:
                    error_detail = f"Erreur de configuration ou prompt manquant pour l'agent de génération de code : {ve}"
                    await websocket.send_text(json.dumps({"command": "addMessage", "role": "error", "text": error_detail}))
                    logger.error(error_detail, exc_info=True)
                    agent_results[output_key] = {"error": error_detail}
                except json.JSONDecodeError as e:
                    error_detail = f"Le client local du générateur de code a renvoyé une réponse non-JSON ou JSON invalide. Erreur : {e}"
                    await websocket.send_text(json.dumps({"command": "addMessage", "role": "error", "text": error_detail}))
                    logger.error(error_detail, exc_info=True)
                    agent_results[output_key] = {"error": error_detail}
                except Exception as e:
                    error_detail = f"Une erreur inattendue est survenue lors de l'appel de 'a2a_codegen_agent' via le client local : {e}"
                    await websocket.send_text(json.dumps({"command": "addMessage", "role": "error", "text": error_detail}))
                    logger.error(error_detail, exc_info=True)
                    agent_results[output_key] = {"error": error_detail}

            elif agent_name == "git_agent":
                try:
                    git_agent_url = get_agent_url(agent_name)
                    logger.info(f"Calling Git Agent (HTTP POST) at: {git_agent_url}")
                    await websocket.send_text(json.dumps({"command": "addMessage", "role": "system", "text": f"Host Agent appelle le Git Agent pour l'action '{resolved_parameters.get('action')}'..."}))

                    # --- CORRECTION ICI : Construction du payload pour le GitAgentServer ---
                    git_request_payload = {
                        "taskId": session_id, # Utilisez session_id comme taskId pour le suivi
                        "message": {
                            "role": "user",
                            "parts": [
                                {"text": json.dumps(resolved_parameters)} # Sérialise les paramètres en JSON string
                            ]
                        }
                    }
                    # --- FIN DE LA CORRECTION ---

                    async with httpx.AsyncClient(timeout=300.0) as client: # Timeout augmenté pour les opérations Git potentiellement longues
                        response = await client.post(
                            git_agent_url,
                            json=git_request_payload,
                            headers={"Content-Type": "application/json"}
                        )
                        response.raise_for_status()
                    
                    git_agent_response_data = response.json()
                    logger.info(f"Raw response from Git Agent: {json.dumps(git_agent_response_data)}")

                    if git_agent_response_data.get("state") == "completed":
                        # --- CORRECTION ICI : Extraction du 'result' réel de l'agent Git ---
                        agent_results[output_key] = git_agent_response_data.get("result", {})
                        intermediate_results[output_key] = git_agent_response_data.get("result", {})
                        context_manager.update_intermediate_results(session_id, output_key, git_agent_response_data.get("result", {}))
                        # --- FIN DE LA CORRECTION ---

                        await websocket.send_text(json.dumps({"command": "addMessage", "role": "system", "text": f"Git Agent : Opération '{resolved_parameters.get('action')}' terminée avec succès."}))
                        
                        # Vous pouvez ajouter une logique pour afficher des messages spécifiques du résultat du git_agent
                        # Par exemple, si le résultat contient un message de confirmation :
                        if isinstance(git_agent_response_data.get("result"), dict) and "message" in git_agent_response_data["result"]:
                             await websocket.send_text(json.dumps({"command": "addMessage", "role": "system", "text": f"Détails Git : {git_agent_response_data['result']['message']}"}))

                    else:
                        error_msg = f"Erreur du Git Agent : {git_agent_response_data.get('state', 'inconnu')}. Détails : {git_agent_response_data.get('result', 'N/A')}"
                        logger.error(error_msg)
                        await websocket.send_text(json.dumps({"command": "addMessage", "role": "error", "text": error_msg}))
                        agent_results[output_key] = {"error": error_msg}

                except httpx.HTTPStatusError as e:
                    error_detail = f"Le Git Agent a échoué avec une erreur HTTP {e.response.status_code} : {e.response.text}"
                    await websocket.send_text(json.dumps({"command": "addMessage", "role": "error", "text": error_detail}))
                    logger.error(error_detail, exc_info=True)
                    agent_results[output_key] = {"error": error_detail}
                except httpx.RequestError as e:
                    error_detail = f"Erreur réseau : impossible de se connecter au Git Agent à {git_agent_url}. Est-il en cours d'exécution sur http://localhost:8008 ? Erreur : {e}"
                    await websocket.send_text(json.dumps({"command": "addMessage", "role": "error", "text": error_detail}))
                    logger.error(error_detail, exc_info=True)
                    agent_results[output_key] = {"error": error_detail}
                except json.JSONDecodeError as e:
                    error_detail = f"Le Git Agent a renvoyé une réponse non-JSON ou JSON invalide. Erreur : {e}. Réponse brute : {response.text if 'response' in locals() else 'N/A'}"
                    await websocket.send_text(json.dumps({"command": "addMessage", "role": "error", "text": error_detail}))
                    logger.error(error_detail, exc_info=True)
                    agent_results[output_key] = {"error": error_detail}
                except Exception as e:
                    error_detail = f"Une erreur inattendue est survenue lors de l'appel du Git Agent : {e}"
                    await websocket.send_text(json.dumps({"command": "addMessage", "role": "error", "text": error_detail}))
                    logger.error(error_detail, exc_info=True)
                    agent_results[output_key] = {"error": error_detail}

            else: # Logique existante pour les autres agents génériques (qui acceptent les params directement)
                try:
                    agent_url = get_agent_url(agent_name)
                    async with httpx.AsyncClient(timeout=60.0) as client:
                        response = await client.post(agent_url, json=resolved_parameters)
                        response.raise_for_status()
                        agent_response_data = response.json()

                        agent_results[output_key] = agent_response_data
                        intermediate_results[output_key] = agent_response_data
                        context_manager.update_intermediate_results(session_id, output_key, agent_response_data)

                        await websocket.send_text(json.dumps({"command": "addMessage", "role": "system", "text": f"'{agent_name}' terminé. Traitement des résultats..."}))
                        logger.info(f"Response from {agent_name}: {agent_response_data}")

                        # ... votre logique existante pour les fichiers et _content keys ...
                        if "status" in agent_response_data and agent_response_data["status"] == "success":
                            if "files" in agent_response_data and isinstance(agent_response_data["files"], list):
                                for file_data in agent_response_data["files"]:
                                    if "path" in file_data and "content" in file_data:
                                        await websocket.send_text(json.dumps({
                                            "command": "addFileContent", # <<< COMMANDE SPÉCIFIQUE POUR LES FICHIERS
                                            "filename": file_data["path"],
                                            "content": file_data["content"]
                                        }))
                                        await asyncio.sleep(0.01)
                                        context_manager.add_file_to_context(session_id, file_data["path"], file_data["content"])
                            # Fallback pour l'ancien format _content
                            for key, value in agent_response_data.items():
                                if key.endswith("_content") and isinstance(value, str):
                                    actual_filename = _deduce_filename_from_key(key, resolved_parameters)
                                    await websocket.send_text(json.dumps({
                                        "command": "addFileContent", # <<< COMMANDE SPÉCIFIQUE POUR LES FICHIERS
                                        "filename": actual_filename,
                                        "content": value
                                    }))
                                    await asyncio.sleep(0.1)
                                    context_manager.add_file_to_context(session_id, actual_filename, value)

                except ValueError as ve:
                    error_detail = f"Erreur de configuration : {ve}"
                    await websocket.send_text(json.dumps({"command": "addMessage", "role": "error", "text": error_detail}))
                    agent_results[output_key] = {"error": error_detail}
                except httpx.HTTPStatusError as e:
                    error_detail = f"L'agent '{agent_name}' a échoué avec une erreur HTTP {e.response.status_code} : {e.response.text}"
                    await websocket.send_text(json.dumps({"command": "addMessage", "role": "error", "text": error_detail}))
                    logger.error(error_detail, exc_info=True)
                    agent_results[output_key] = {"error": error_detail}
                except httpx.RequestError as e:
                    error_detail = f"Erreur réseau : impossible de se connecter à '{agent_name}' à {agent_url}. Vérifiez si l'agent est en cours d'exécution. Erreur : {e}"
                    await websocket.send_text(json.dumps({"command": "addMessage", "role": "error", "text": error_detail}))
                    logger.error(error_detail, exc_info=True)
                    agent_results[output_key] = {"error": error_detail}
                except json.JSONDecodeError as e:
                    error_detail = f"L'agent '{agent_name}' a renvoyé une réponse non-JSON. Erreur : {e}"
                    await websocket.send_text(json.dumps({"command": "addMessage", "role": "error", "text": error_detail}))
                    logger.error(error_detail, exc_info=True)
                    agent_results[output_key] = {"error": error_detail}
                except Exception as e:
                    error_detail = f"Une erreur inattendue est survenue lors de l'appel de '{agent_name}' : {e}"
                    await websocket.send_text(json.dumps({"command": "addMessage", "role": "error", "text": error_detail}))
                    logger.error(error_detail, exc_info=True)
                    agent_results[output_key] = {"error": error_detail}


        final_response_message = await llm_provider.synthesize_response(user_prompt, agent_results, session_id)
        final_output_for_client = f"--- Tâche terminée ---\n{final_response_message}" # Message de fin de tâche plus convivial
        await websocket.send_text(json.dumps({"command": "addMessage", "role": "assistant", "text": final_output_for_client}))
        context_manager.add_message_to_history(session_id, "agent", final_output_for_client)

    except Exception as e:
        logger.exception(f"Une erreur est survenue lors du traitement du Host Agent pour {session_id} : {e}")
        error_msg = f"Une erreur interne est survenue : {e}"
        await websocket.send_text(json.dumps({"command": "addMessage", "role": "error", "text": error_msg}))
        context_manager.add_message_to_history(session_id, "agent", error_msg)

async def process_prompt_and_collect_response(user_prompt: str, session_id: str, intermediate_results: Dict[str, Any]) -> Tuple[str, List[Dict[str, str]]]:
    """
    Gère le traitement du prompt principal, collecte toutes les réponses et les fichiers, et les renvoie.
    Utilisé par l'endpoint HTTP (non par l'extension).
    """
    generated_files_list: List[Dict[str, str]] = []

    if llm_provider is None:
        error_msg = "Host Agent n'est pas entièrement fonctionnel : le fournisseur LLM n'a pas pu s'initialiser. Vérifiez les logs du serveur."
        logger.error(error_msg)
        return error_msg, generated_files_list

    action_plan_response = await llm_provider.determine_action_plan(user_prompt, session_id)

    if "error" in action_plan_response:
        error_msg = f"Erreur lors de la détermination du plan d'action: {action_plan_response['error']}. Sortie LLM brute: {action_plan_response.get('raw_response')}"
        logger.error(error_msg)
        return error_msg, generated_files_list

    if "response" in action_plan_response:
        return action_plan_response["response"], generated_files_list

    action_plan: List[Dict[str, Any]] = action_plan_response.get("action_plan", [])

    if not action_plan:
        response_text = "Host Agent n'a pas pu déterminer de plan d'action clair à partir de votre prompt. Veuillez reformuler."
        logger.warning(response_text)
        return response_text, generated_files_list

    agent_results: Dict[str, Any] = {}

    for i, action in enumerate(action_plan):
        agent_name = action.get("agent")
        parameters = action.get("parameters", {})
        output_key = action.get("output_key", f"step_{i}_output")

        if not agent_name:
            logger.warning(f"Ignorer l'action {i} : le champ 'agent' est manquant dans le plan d'action.")
            agent_results[output_key] = {"error": "Nom d'agent manquant dans le plan d'action."}
            continue

        logger.info(f"Preparing to call {agent_name} for action '{output_key}' with params: {parameters}")

        resolved_parameters = replace_placeholders(parameters, intermediate_results)
        logger.info(f"Resolved parameters for {agent_name}: {resolved_parameters}")

        if agent_name == "a2a_codegen_agent":
            try:
                local_client_url = get_agent_url(agent_name)
                logger.info(f"Calling A2A CodeGen Local Client (HTTP POST) at: {local_client_url}")

                codegen_request_payload = {
                    "task_id": session_id,
                    "prompt": resolved_parameters.get("prompt", user_prompt),
                    "project_name": resolved_parameters.get("project_name", "my-generated-project"),
                    "language_framework": resolved_parameters.get("language_framework", "any"),
                    "context": resolved_parameters.get("context")
                }

                if not codegen_request_payload["prompt"]:
                    raise ValueError("Le prompt final pour l'appel de l'agent de génération de code est vide après résolution.")

                async with httpx.AsyncClient(timeout=600.0) as client:
                    local_client_response = await client.post(
                        local_client_url,
                        json=codegen_request_payload
                    )
                    local_client_response.raise_for_status()

                codegen_agent_aggregated_response = local_client_response.json()
                logger.info(f"Response from A2A CodeGen Local Client: {codegen_agent_aggregated_response.get('status')}")

                if codegen_agent_aggregated_response.get("status") == "success":
                    agent_results[output_key] = codegen_agent_aggregated_response
                    intermediate_results[output_key] = codegen_agent_aggregated_response
                    context_manager.update_intermediate_results(session_id, output_key, codegen_agent_aggregated_response)

                    for file_data in codegen_agent_aggregated_response.get("files", []):
                        generated_files_list.append({
                            "filename": file_data["path"],
                            "content": file_data["content"]
                        })
                        context_manager.add_file_to_context(session_id, file_data["path"], file_data["content"])

                else:
                    error_msg = f"Erreur du client local du générateur de code : {codegen_agent_aggregated_response.get('explanation', 'Erreur inconnue.')} - Détails : {codegen_agent_aggregated_response.get('error_details', 'N/A')}"
                    logger.error(error_msg)
                    agent_results[output_key] = {"error": error_msg}


            except httpx.HTTPStatusError as e:
                error_detail = f"Le client local du générateur de code a échoué avec une erreur HTTP {e.response.status_code} : {e.response.text}"
                logger.error(error_detail, exc_info=True)
                agent_results[output_key] = {"error": error_detail}
            except httpx.RequestError as e:
                error_detail = f"Erreur réseau : impossible de se connecter au client local du générateur de code à {local_client_url}. Est-il en cours d'exécution sur http://localhost:8006 ?"
                logger.error(error_detail, exc_info=True)
                agent_results[output_key] = {"error": error_detail}
            except ValueError as ve:
                    error_detail = f"Erreur de configuration ou prompt manquant pour l'agent de génération de code : {ve}"
                    logger.error(error_detail, exc_info=True)
                    agent_results[output_key] = {"error": error_detail}
            except json.JSONDecodeError as e:
                error_detail = f"Le client local du générateur de code a renvoyé une réponse non-JSON ou JSON invalide. Erreur : {e}"
                logger.error(error_detail, exc_info=True)
                agent_results[output_key] = {"error": error_detail}
            except Exception as e:
                error_detail = f"Une erreur inattendue est survenue lors de l'appel de 'a2a_codegen_agent' via le client local : {e}"
                logger.error(error_detail, exc_info=True)
                agent_results[output_key] = {"error": error_detail}

        elif agent_name == "git_agent":
            try:
                git_agent_url = get_agent_url(agent_name)
                logger.info(f"Calling Git Agent (HTTP POST) at: {git_agent_url}")

                # --- CORRECTION ICI : Construction du payload pour le GitAgentServer ---
                git_request_payload = {
                    "taskId": session_id,
                    "message": {
                        "role": "user",
                        "parts": [
                            {"text": json.dumps(resolved_parameters)}
                        ]
                    }
                }
                # --- FIN DE LA CORRECTION ---

                async with httpx.AsyncClient(timeout=300.0) as client:
                    response = await client.post(
                        git_agent_url,
                        json=git_request_payload,
                        headers={"Content-Type": "application/json"}
                    )
                    response.raise_for_status()
                
                git_agent_response_data = response.json()
                logger.info(f"Raw response from Git Agent: {json.dumps(git_agent_response_data)}")

                if git_agent_response_data.get("state") == "completed":
                    # --- CORRECTION ICI : Extraction du 'result' réel de l'agent Git ---
                    agent_results[output_key] = git_agent_response_data.get("result", {})
                    intermediate_results[output_key] = git_agent_response_data.get("result", {})
                    context_manager.update_intermediate_results(session_id, output_key, git_agent_response_data.get("result", {}))
                    # --- FIN DE LA CORRECTION ---

                else:
                    error_msg = f"Erreur du Git Agent : {git_agent_response_data.get('state', 'inconnu')}. Détails : {git_agent_response_data.get('result', 'N/A')}"
                    logger.error(error_msg)
                    agent_results[output_key] = {"error": error_msg}

            except httpx.HTTPStatusError as e:
                error_detail = f"Le Git Agent a échoué avec une erreur HTTP {e.response.status_code} : {e.response.text}"
                logger.error(error_detail, exc_info=True)
                agent_results[output_key] = {"error": error_detail}
            except httpx.RequestError as e:
                error_detail = f"Erreur réseau : impossible de se connecter au Git Agent à {git_agent_url}. Est-il en cours d'exécution sur http://localhost:8008 ? Erreur : {e}"
                logger.error(error_detail, exc_info=True)
                agent_results[output_key] = {"error": error_detail}
            except json.JSONDecodeError as e:
                error_detail = f"Le Git Agent a renvoyé une réponse non-JSON ou JSON invalide. Erreur : {e}. Réponse brute : {response.text if 'response' in locals() else 'N/A'}"
                logger.error(error_detail, exc_info=True)
                agent_results[output_key] = {"error": error_detail}
            except Exception as e:
                error_detail = f"Une erreur inattendue est survenue lors de l'appel du Git Agent : {e}"
                logger.error(error_detail, exc_info=True)
                agent_results[output_key] = {"error": error_detail}

        else: # Logique existante pour les autres agents génériques
            try:
                agent_url = get_agent_url(agent_name)
                async with httpx.AsyncClient(timeout=60.0) as client:
                    response = await client.post(agent_url, json=resolved_parameters)
                    response.raise_for_status()
                    agent_response_data = response.json()

                    agent_results[output_key] = agent_response_data
                    intermediate_results[output_key] = agent_response_data
                    context_manager.update_intermediate_results(session_id, output_key, agent_response_data)

                    logger.info(f"Response from {agent_name}: {agent_response_data}")

                    if "status" in agent_response_data and agent_response_data["status"] == "success":
                        if "files" in agent_response_data and isinstance(agent_response_data["files"], list):
                                for file_data in agent_response_data["files"]:
                                    if "path" in file_data and "content" in file_data:
                                        generated_files_list.append({
                                            "filename": file_data["path"],
                                            "content": file_data["content"]
                                        })
                                        context_manager.add_file_to_context(session_id, file_data["path"], file_data["content"])
                        for key, value in agent_response_data.items():
                            if key.endswith("_content") and isinstance(value, str):
                                actual_filename = _deduce_filename_from_key(key, resolved_parameters)
                                generated_files_list.append({
                                    "filename": actual_filename,
                                    "content": value
                                })
                                context_manager.add_file_to_context(session_id, actual_filename, value)

            except ValueError as ve:
                error_detail = f"Erreur de configuration : {ve}"
                logger.error(error_detail)
                agent_results[output_key] = {"error": error_detail}
            except httpx.HTTPStatusError as e:
                error_detail = f"L'agent '{agent_name}' a échoué avec une erreur HTTP {e.response.status_code} : {e.response.text}"
                logger.error(error_detail)
                agent_results[output_key] = {"error": error_detail}
            except httpx.RequestError as e:
                error_detail = f"Erreur réseau : impossible de se connecter à '{agent_name}' à {agent_url}. Vérifiez si l'agent est en cours d'exécution. Erreur : {e}"
                logger.error(error_detail)
                agent_results[output_key] = {"error": error_detail}
            except json.JSONDecodeError as e:
                error_detail = f"L'agent '{agent_name}' a renvoyé une réponse non-JSON. Erreur : {e}"
                logger.error(error_detail)
                agent_results[output_key] = {"error": error_detail}
            except Exception as e:
                error_detail = f"Une erreur inattendue est survenue lors de l'appel de '{agent_name}' : {e}"
                logger.error(error_detail, exc_info=True)
                agent_results[output_key] = {"error": error_detail}


    final_response_message = await llm_provider.synthesize_response(user_prompt, agent_results, session_id)
    final_output_for_client = f"--- Tâche terminée ---\n{final_response_message}"
    return final_output_for_client, generated_files_list


def _deduce_filename_from_key(key: str, parameters: Dict[str, Any]) -> str:
    """Fonction utilitaire pour déduire le nom de fichier à partir d'une clé de contenu et des paramètres de l'agent."""
    if "client_py_content" in key:
        return "client.py"
    elif "server_py_content" in key:
        return "server.py"
    elif "requirements_txt_content" in key:
        return "requirements.txt"
    elif "readme_md_content" in key:
        return "README.md"
    elif "workflow_content" in key:
        return parameters.get("workflow_name", "workflow.yml")
    else:
        # Fallback pour d'autres types de contenu, ajoute .txt par défaut
        return key.replace("_content", "") + ".txt"

def replace_placeholders(data: Any, results: Dict[str, Any]) -> Any:
    """Remplace récursivement les placeholders comme {{key.subkey}} dans un dictionnaire/liste/chaîne."""
    if isinstance(data, dict):
        return {k: replace_placeholders(v, results) for k, v in data.items()}
    elif isinstance(data, list):
        return [replace_placeholders(elem, results) for elem in data]
    elif isinstance(data, str) and data.startswith("{{") and data.endswith("}}"):
        path = data[2:-2].strip().split('.')
        current_val = results
        try:
            for part in path:
                if isinstance(current_val, dict):
                    current_val = current_val.get(part)
                elif isinstance(current_val, list) and part.isdigit():
                    idx = int(part)
                    if 0 <= idx < len(current_val):
                        current_val = current_val[idx]
                    else:
                        raise IndexError(f"L'indice de liste {idx} est hors limites.")
                else:
                    raise KeyError(f"Partie de chemin invalide : '{part}' ou non-concordance de type dans le chemin '{data}'")
                if current_val is None:
                    raise KeyError(f"La partie de chemin '{part}' a résolu à None.")
            return current_val
        except (KeyError, IndexError, TypeError) as e:
            logger.warning(f"Échec de la résolution du placeholder '{data}' : {e}. Retour du placeholder original.")
            return data
    return data


if __name__ == "__main__":
    # Configure Uvicorn pour l'application principale (Host Agent)
    # Assurez-vous que lifespan="on" est activé pour que les événements startup/shutdown soient déclenchés.
    config = uvicorn.Config(app, host="0.0.0.0", port=8000, log_level="info", lifespan="on")
    server = uvicorn.Server(config)
    # Exécute le serveur principal. Il gérera son propre cycle de vie et celui de la tâche de fond du client bridge.
    asyncio.run(server.serve())