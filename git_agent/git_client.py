# import asyncio
# import requests
# import json
# import os
# import sys
# import logging
# import uvicorn
# from fastapi import FastAPI, HTTPException, status
# from pydantic import BaseModel, Field
# from typing import List, Optional, Dict, Any, Literal
# from dotenv import load_dotenv

# # --- Configuration et Initialisation du Logging ---
# logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - [GitClientBridge] %(message)s')
# logger = logging.getLogger(__name__)

# load_dotenv() # Charge les variables d'environnement depuis un fichier .env

# # --- Variables d'Environnement ---
# # L'URL où votre VRAI Git Agent écoute les commandes (celui qui reçoit le payload et exécute git)
# # Par défaut, nous utilisons l'URL de votre script client original.
# GIT_AGENT_SERVER_HTTP_URL = os.getenv("A2A_GIT_AGENT_SERVER_HTTP_URL", "http://localhost:8008/v1/tasks/send")

# if not GIT_AGENT_SERVER_HTTP_URL:
#     logger.critical("ERREUR: A2A_GIT_AGENT_SERVER_HTTP_URL n'est pas configurée dans le fichier .env. Le client bridge ne peut pas fonctionner.")
#     sys.exit(1)

# # --- Modèles de Données pour la Requête et la Réponse du Bridge ---
# class GitCommandRequest(BaseModel):
#     """
#     Modèle de la requête HTTP que le Host Agent envoie à ce Git Client Bridge.
#     """
#     task_id: str = Field(..., description="Un identifiant unique pour cette tâche Git.")
#     prompt: str = Field(..., description="La commande Git en langage naturel à exécuter.")
#     # On pourrait ajouter d'autres champs si le Git Agent sous-jacent en avait besoin,
#     # comme 'repository_path', 'branch_name', etc.
#     context: Optional[Dict[str, Any]] = None # Pourrait transporter des informations supplémentaires

# class GitCommandResponse(BaseModel):
#     """
#     Modèle de la réponse HTTP que ce Git Client Bridge renvoie au Host Agent.
#     """
#     task_id: str
#     status: Literal["success", "error"]
#     output: str = Field(..., description="Le message de sortie de l'agent Git.")
#     error_details: Optional[str] = None
#     # On pourrait ajouter des champs comme 'raw_agent_response' si le Host Agent a besoin de la réponse JSON complète.

# # --- Initialisation de l'Application FastAPI ---
# app = FastAPI(
#     title="A2A Git Local Client (HTTP Bridge)",
#     description="Un microservice qui reçoit des requêtes HTTP du Host Agent et les transfère à l'Agent Git via HTTP POST, puis renvoie la réponse agrégée.",
#     version="0.1.0"
# )

# # Variable globale pour stocker l'instance du serveur Uvicorn du client bridge
# # Ceci est nécessaire pour pouvoir l'arrêter proprement lors de l'arrêt du Host Agent.
# bridge_server: Optional[uvicorn.Server] = None

# # --- Endpoint FastAPI ---
# @app.post("/send_git_command", response_model=GitCommandResponse, status_code=status.HTTP_200_OK)
# async def send_git_command_endpoint(request: GitCommandRequest):
#     logger.info(f"Received HTTP POST request for task_id: {request.task_id}")
#     logger.debug(f"Request payload: {request.model_dump_json(indent=2)}")

#     response_output: str = "No output provided."
#     response_status: Literal["success", "error"] = "error"
#     error_details: Optional[str] = None

#     try:
#         logger.info(f"Forwarding command to A2A Git Agent Server: {GIT_AGENT_SERVER_HTTP_URL}")
        
#         # Le payload pour votre Git Agent original
#         git_agent_payload = {
#             "taskId": request.task_id, # Utilise le task_id du client bridge
#             "message": {
#                 "role": "user",
#                 "parts": [{"text": request.prompt}]
#             }
#         }
        
#         # Utilisation de requests.post pour communiquer avec votre agent Git
#         # On utilise asyncio.to_thread pour exécuter la requête synchrone dans un thread séparé
#         # afin de ne pas bloquer l'event loop d'asyncio/FastAPI.
#         response = await asyncio.to_thread(
#             requests.post,
#             GIT_AGENT_SERVER_HTTP_URL,
#             json=git_agent_payload,
#             headers={"Content-Type": "application/json"},
#             timeout=300 # Timeout de 5 minutes pour la requête à l'agent Git
#         )
#         response.raise_for_status()  # Lève une exception pour les codes d'erreur 4xx/5xx

#         git_agent_response_data = response.json()
#         logger.info(f"Successfully received response from Git Agent for task_id: {request.task_id}")
#         logger.debug(f"Raw Git Agent response: {json.dumps(git_agent_response_data, indent=2)}")

#         # Extrait l'information pertinente de la réponse de l'agent Git
#         # Adaptez cette logique si la structure de réponse de votre agent Git change.
#         if 'task' in git_agent_response_data and 'messages' in git_agent_response_data['task'] and \
#            git_agent_response_data['task']['messages']:
            
#             # Assuming the agent returns its primary response in the first message part
#             agent_message_parts = git_agent_response_data['task']['messages'][0]['parts']
#             if agent_message_parts:
#                 response_output = agent_message_parts[0].get('text', 'No text part found in agent response.')
#             else:
#                 response_output = "Git Agent returned an empty message list."
#                 logger.warning(f"Git Agent response for {request.task_id} had empty message parts: {git_agent_response_data}")

#             response_status = "success"
#         else:
#             response_output = f"Git Agent response for task {request.task_id} has unexpected structure."
#             error_details = f"Unexpected Git Agent response structure: {git_agent_response_data}"
#             logger.error(error_details)
#             response_status = "error"

#     except requests.exceptions.Timeout:
#         error_message = f"Timeout (5min) while waiting for response from A2A Git Agent Server for task {request.task_id}."
#         logger.error(error_message)
#         error_details = error_message
#         response_status = "error"
#     except requests.exceptions.ConnectionError as e:
#         error_message = f"Connection error to A2A Git Agent Server ({GIT_AGENT_SERVER_HTTP_URL}): {e}. Is the Git Agent running?"
#         logger.critical(error_message)
#         error_details = error_message
#         response_status = "error"
#     except requests.exceptions.HTTPError as e:
#         error_message = f"HTTP error from A2A Git Agent Server: {e}. Status Code: {e.response.status_code}. Response: {e.response.text}"
#         logger.error(error_message)
#         error_details = error_message
#         response_status = "error"
#     except json.JSONDecodeError as e:
#         error_message = f"Failed to decode JSON from A2A Git Agent Server: {e}. Raw response: {response.text if 'response' in locals() else 'N/A'}"
#         logger.error(error_message)
#         error_details = error_message
#         response_status = "error"
#     except Exception as e:
#         error_message = f"An unexpected error occurred while communicating with Git Agent: {e}"
#         logger.critical(error_message, exc_info=True)
#         error_details = error_message
#         response_status = "error"

#     final_response_payload = GitCommandResponse(
#         task_id=request.task_id,
#         status=response_status,
#         output=response_output,
#         error_details=error_details
#     )
#     logger.info(f"Returning HTTP response for task_id: {request.task_id} with status: {response_status}")
#     return final_response_payload

# # --- Fonction pour démarrer le serveur du client bridge ---
# async def start_git_client_bridge_server(host: str = "0.0.0.0", port: int = 8007): # Utilisez un port différent, e.g., 8007
#     """
#     Démarre le serveur FastAPI du client bridge Git.
#     """
#     global bridge_server
#     config = uvicorn.Config(app, host=host, port=port, log_level="info", lifespan="on")
#     bridge_server = uvicorn.Server(config)
#     logger.info(f"A2A Git Local Client (bridge) starting on {host}:{port}...")
#     await bridge_server.serve()
#     logger.info(f"A2A Git Local Client (bridge) on {host}:{port} has shut down.")

# # --- Point d'entrée pour l'exécution directe (pour le test standalone) ---
# if __name__ == "__main__":
#     # Pour lancer ce client bridge directement pour des tests, utilisez:
#     # python your_git_client_bridge_file_name.py
#     # Il écoutera sur localhost:8007
#     # Assurez-vous que votre Git Agent est déjà en cours d'exécution sur localhost:8006
#     logger.info("Démarrage direct du A2A Git Local Client (bridge) pour les tests.")
#     asyncio.run(start_git_client_bridge_server())

# git_client (Votre Git Client Bridge)
# import asyncio
# import httpx
# import json
# import os
# import sys
# import logging
# import uvicorn
# import base64 
# from fastapi import FastAPI, HTTPException, status
# from pydantic import BaseModel, Field
# from typing import List, Optional, Dict, Any, Literal, Union
# from dotenv import load_dotenv

# # --- Configuration et Initialisation du Logging ---
# logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - [GitClientBridge] %(message)s')
# logger = logging.getLogger(__name__)

# load_dotenv() # Charge les variables d'environnement depuis un fichier .env

# # --- Variables d'Environnement ---
# GIT_AGENT_SERVER_HTTP_URL = os.getenv("A2A_GIT_AGENT_SERVER_HTTP_URL", "http://localhost:8008/v1/tasks/send")

# if not GIT_AGENT_SERVER_HTTP_URL:
#     logger.critical("ERREUR: A2A_GIT_AGENT_SERVER_HTTP_URL n'est pas configurée dans le fichier .env. Le client bridge ne peut pas fonctionner.")
#     sys.exit(1)

# # --- Modèles de Données ---

# # Le bridge reçoit une description en langage naturel et un contexte
# class GitActionRequest(BaseModel):
#     taskId: str
#     git_command_description: str = Field(..., description="Description en langage naturel de la commande Git à exécuter.")
#     project_context: Optional[Dict[str, Any]] = Field(None, description="Contexte du projet pertinent pour l'opération Git, par exemple des fichiers à pousser ou des détails de dépôt.")
#     # --- DÉBUT DE LA MODIFICATION (1/3) ---
#     # Ajout du champ pour les arguments MCP déjà résolus par le Host Agent
#     resolved_mcp_arguments: Optional[Dict[str, Any]] = Field(None, description="Arguments de l'outil MCP déjà résolus par l'orchestrateur parent, à passer directement à l'Agent Git Server.")
#     # --- FIN DE LA MODIFICATION (1/3) ---


# class GitAgentServerResponse(BaseModel):
#     state: Literal["completed", "failed", "in_progress"]
#     result: Optional[Any] = None
#     detail: Optional[str] = None

# # Ce modèle correspond exactement au `TaskRequest` de votre `git_agent_server.py`
# class RealGitAgentServerTaskRequest(BaseModel):
#     taskId: str
#     message: Dict[str, Any] # Le serveur Git Agent attend un dictionnaire sous la clé "message"
#     # --- DÉBUT DE LA MODIFICATION (2/3) ---
#     # Ajout du champ pour les arguments MCP déjà résolus, correspondant au modèle de server.py
#     resolved_mcp_arguments: Optional[Dict[str, Any]] = None
#     # --- FIN DE LA MODIFICATION (2/3) ---


# # --- Initialisation de l'Application FastAPI du Bridge ---
# app = FastAPI(
#     title="A2A Git Local Client (HTTP Bridge)",
#     description="Un microservice qui reçoit des requêtes Git structurées du Host Agent et les transfère directement à l'Agent Git Server.",
#     version="0.1.4" # Version mise à jour
# )

# # Variable globale pour stocker l'instance du serveur Uvicorn du client bridge
# bridge_server: Optional[uvicorn.Server] = None

# # --- Endpoint FastAPI du Bridge ---
# @app.post("/send_git_command", response_model=GitAgentServerResponse, status_code=status.HTTP_200_OK)
# async def send_git_command_endpoint(request: GitActionRequest): 
#     logger.info(f"Received high-level Git command description from Host Agent for taskId: {request.taskId}")
#     logger.debug(f"Description: {request.git_command_description}")
#     if request.project_context:
#         logger.debug(f"Project context: {json.dumps(request.project_context, indent=2)}")
#     # --- NOUVEAU LOG ---
#     if request.resolved_mcp_arguments:
#         logger.info(f"Received resolved MCP arguments from Host Agent. Tool: {request.resolved_mcp_arguments.get('name')}")
#         logger.debug(f"Resolved MCP Arguments: {json.dumps(request.resolved_mcp_arguments, indent=2)}")
#     # --- FIN NOUVEAU LOG ---

#     try:
#         logger.info(f"Forwarding command description to A2A Git Agent Server: {GIT_AGENT_SERVER_HTTP_URL}")
        
#         # Construit le message pour le GitAgentServer
#         message_for_real_git_agent = {
#             "parts": [
#                 {
#                     "text": request.git_command_description
#                 }
#             ]
#         }
#         # Ajoutez le project_context si présent, pour que le GitAgentServer puisse l'utiliser.
#         # Il est important de le rendre visible au LLM interne du GitAgentServer pour les fallbacks.
#         if request.project_context:
#             message_for_real_git_agent["parts"].append({
#                 "text": f"\n--- CONTEXTE DU PROJET POUR L'OPÉRATION GIT ---\n{json.dumps(request.project_context, ensure_ascii=False)}\n--- FIN CONTEXTE DU PROJET ---"
#             })
        
#         # --- DÉBUT DE LA MODIFICATION (3/3) ---
#         # Inclure le champ resolved_mcp_arguments dans le payload vers le Git Agent Server
#         payload_for_real_git_agent = RealGitAgentServerTaskRequest(
#             taskId=request.taskId,
#             message=message_for_real_git_agent,
#             resolved_mcp_arguments=request.resolved_mcp_arguments # Passer le nouveau champ
#         ).model_dump(by_alias=True, exclude_unset=True)
#         # --- FIN DE LA MODIFICATION (3/3) ---


#         logger.debug(f"Payload sent to real Git Agent Server: {json.dumps(payload_for_real_git_agent, indent=2)}")

#         async with httpx.AsyncClient(timeout=300.0) as client: # Timeout de 5 minutes
#             response = await client.post(
#                 GIT_AGENT_SERVER_HTTP_URL,
#                 json=payload_for_real_git_agent, 
#                 headers={"Content-Type": "application/json"}
#             )
#             response.raise_for_status()  # Lève une exception pour les codes d'erreur 4xx/5xx

#         git_agent_response_data = response.json()
#         logger.info(f"Successfully received response from Git Agent Server for taskId: {request.taskId}")
#         logger.debug(f"Raw Git Agent Server response: {json.dumps(git_agent_response_data, indent=2)}")

#         return GitAgentServerResponse(**git_agent_response_data)

#     except httpx.TimeoutException:
#         error_message = f"Timeout ({300}s) while waiting for response from A2A Git Agent Server for taskId {request.taskId}."
#         logger.error(error_message)
#         raise HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail=error_message)
#     except httpx.ConnectError as e:
#         error_message = f"Connection error to A2A Git Agent Server ({GIT_AGENT_SERVER_HTTP_URL}): {e}. Is the Git Agent running on {GIT_AGENT_SERVER_HTTP_URL.split('/v1/tasks')[0]}?"
#         logger.critical(error_message)
#         raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=error_message)
#     except httpx.HTTPStatusError as e:
#         error_message = f"HTTP error from A2A Git Agent Server. Status Code: {e.response.status_code}. Response: {e.response.text}"
#         logger.error(error_message)
#         raise HTTPException(status_code=e.response.status_code, detail=error_message)
#     except json.JSONDecodeError as e:
#         error_message = f"Failed to decode JSON from A2A Git Agent Server: {e}. Raw response: {response.text if 'response' in locals() else 'N/A'}"
#         logger.error(error_message)
#         raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=error_message)
#     except Exception as e:
#         error_message = f"An unexpected error occurred while communicating with Git Agent: {e}"
#         logger.critical(error_message, exc_info=True)
#         raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

# # --- Fonction pour démarrer le serveur du client bridge ---
# async def start_git_client_bridge_server(host: str = "0.0.0.0", port: int = 8007): # Port pour le bridge Git
#     """
#     Démarre le serveur FastAPI du client bridge Git.
#     """
#     global bridge_server
#     config = uvicorn.Config(app, host=host, port=port, log_level="info", lifespan="on")
#     bridge_server = uvicorn.Server(config)
#     logger.info(f"A2A Git Local Client (bridge) starting on {host}:{port}...")
#     await bridge_server.serve()
#     logger.info(f"A2A Git Local Client (bridge) on {host}:{port} has shut down.")

# # --- Point d'entrée pour l'exécution directe du bridge (principalement pour le débogage/test autonome) ---
# if __name__ == "__main__":
#     asyncio.run(start_git_client_bridge_server())



# git_client.py (Version Complete & Compatible Main)
import asyncio
import httpx
import json
import os
import sys
import logging
import uvicorn
from fastapi import FastAPI, HTTPException, status, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field
from typing import Optional, Any, Literal, Dict
from dotenv import load_dotenv

# --- Configuration ---
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - [GitClientBridge] %(message)s')
logger = logging.getLogger(__name__)
load_dotenv()

GIT_AGENT_SERVER_HTTP_URL = os.getenv("A2A_GIT_AGENT_SERVER_HTTP_URL", "http://localhost:8008/v1/tasks/send")

# --- Modèles Permissifs ---
class GitActionRequest(BaseModel):
    taskId: str
    git_command_description: str
    project_context: Optional[Any] = None 
    resolved_mcp_arguments: Optional[Any] = None 

class GitAgentServerResponse(BaseModel):
    state: str
    result: Optional[Any] = None
    detail: Optional[str] = None

class RealGitAgentServerTaskRequest(BaseModel):
    taskId: str
    message: Dict[str, Any]
    resolved_mcp_arguments: Optional[Any] = None

app = FastAPI(title="A2A Git Bridge (Auto-Retry)")
bridge_server = None # Variable globale pour le serveur

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    logger.error(f"ERREUR 422 (Format Entrée): {exc.errors()}")
    return JSONResponse(status_code=422, content={"detail": exc.errors()})

@app.post("/send_git_command")
async def send_git_command_endpoint(request: GitActionRequest): 
    logger.info(f"Reçu commande taskId: {request.taskId}")
    
    # 1. Payload Complet (Tentative standard)
    payload_full = RealGitAgentServerTaskRequest(
        taskId=request.taskId,
        message={"parts": [{"text": request.git_command_description}]},
        resolved_mcp_arguments=request.resolved_mcp_arguments
    ).model_dump(exclude_unset=True)

    if request.project_context:
        try:
            ctx_str = json.dumps(request.project_context, default=str, ensure_ascii=False)
            payload_full["message"]["parts"].append({"text": f"\nCTX:\n{ctx_str}"})
        except: pass

    # 2. Payload Léger (Secours)
    payload_light = RealGitAgentServerTaskRequest(
        taskId=request.taskId,
        message={"parts": [{"text": request.git_command_description}]},
        resolved_mcp_arguments=request.resolved_mcp_arguments
    ).model_dump(exclude_unset=True)

    async with httpx.AsyncClient(timeout=300.0) as client:
        try:
            logger.info("Tentative 1 (Full Payload)...")
            response = await client.post(GIT_AGENT_SERVER_HTTP_URL, json=payload_full)
            
            if response.status_code == 422:
                logger.warning("⚠️ Erreur 422 reçue. Passage en mode 'Payload Léger'...")
                response = await client.post(GIT_AGENT_SERVER_HTTP_URL, json=payload_light)

            response.raise_for_status()
            return response.json()

        except Exception as e:
            logger.error(f"Erreur Bridge Finale: {e}")
            return {"state": "failed", "detail": str(e), "result": {"error": str(e)}}

# --- FONCTION CRUCIALE POUR MAIN1.PY ---
async def start_git_client_bridge_server(host: str = "0.0.0.0", port: int = 8007):
    """Fonction appelée par main1.py pour lancer ce serveur en tâche de fond"""
    global bridge_server
    config = uvicorn.Config(app, host=host, port=port, log_level="info")
    bridge_server = uvicorn.Server(config)
    logger.info(f"Démarrage du Bridge Git sur {port}...")
    await bridge_server.serve()

if __name__ == "__main__":
    asyncio.run(start_git_client_bridge_server())# git_client.py (Version Complete & Compatible Main)
import asyncio
import httpx
import json
import os
import sys
import logging
import uvicorn
from fastapi import FastAPI, HTTPException, status, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field
from typing import Optional, Any, Literal, Dict
from dotenv import load_dotenv

# --- Configuration ---
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - [GitClientBridge] %(message)s')
logger = logging.getLogger(__name__)
load_dotenv()

GIT_AGENT_SERVER_HTTP_URL = os.getenv("A2A_GIT_AGENT_SERVER_HTTP_URL", "http://localhost:8008/v1/tasks/send")

# --- Modèles Permissifs ---
class GitActionRequest(BaseModel):
    taskId: str
    git_command_description: str
    project_context: Optional[Any] = None 
    resolved_mcp_arguments: Optional[Any] = None 

class GitAgentServerResponse(BaseModel):
    state: str
    result: Optional[Any] = None
    detail: Optional[str] = None

class RealGitAgentServerTaskRequest(BaseModel):
    taskId: str
    message: Dict[str, Any]
    resolved_mcp_arguments: Optional[Any] = None

app = FastAPI(title="A2A Git Bridge (Auto-Retry)")
bridge_server = None # Variable globale pour le serveur

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    logger.error(f"ERREUR 422 (Format Entrée): {exc.errors()}")
    return JSONResponse(status_code=422, content={"detail": exc.errors()})

@app.post("/send_git_command")
async def send_git_command_endpoint(request: GitActionRequest): 
    logger.info(f"Reçu commande taskId: {request.taskId}")
    
    # 1. Payload Complet (Tentative standard)
    payload_full = RealGitAgentServerTaskRequest(
        taskId=request.taskId,
        message={"parts": [{"text": request.git_command_description}]},
        resolved_mcp_arguments=request.resolved_mcp_arguments
    ).model_dump(exclude_unset=True)

    if request.project_context:
        try:
            ctx_str = json.dumps(request.project_context, default=str, ensure_ascii=False)
            payload_full["message"]["parts"].append({"text": f"\nCTX:\n{ctx_str}"})
        except: pass

    # 2. Payload Léger (Secours)
    payload_light = RealGitAgentServerTaskRequest(
        taskId=request.taskId,
        message={"parts": [{"text": request.git_command_description}]},
        resolved_mcp_arguments=request.resolved_mcp_arguments
    ).model_dump(exclude_unset=True)

    async with httpx.AsyncClient(timeout=300.0) as client:
        try:
            logger.info("Tentative 1 (Full Payload)...")
            response = await client.post(GIT_AGENT_SERVER_HTTP_URL, json=payload_full)
            
            # CORRECTION : Si 422, on écrase 'response' avec le résultat de la 2ème tentative
            if response.status_code == 422:
                logger.warning("⚠️ Erreur 422 reçue. Passage en mode 'Payload Léger' (Retry)...")
                response = await client.post(GIT_AGENT_SERVER_HTTP_URL, json=payload_light)
            
            # Maintenant 'response' contient soit le succès du 1er, soit le résultat du 2ème
            response.raise_for_status()
            return response.json()

        except httpx.HTTPStatusError as e:
            logger.error(f"Erreur HTTP Finale: {e.response.status_code} - {e.response.text}")
            # On retourne une erreur propre pour que le Host Agent la comprenne
            return {
                "state": "failed", 
                "detail": f"Erreur Serveur Git: {e.response.status_code}",
                "result": {"error": e.response.text}
            }
        except Exception as e:
            logger.error(f"Erreur Bridge Finale: {e}")
            return {"state": "failed", "detail": str(e), "result": {"error": str(e)}}

# --- FONCTION CRUCIALE POUR MAIN1.PY ---
async def start_git_client_bridge_server(host: str = "0.0.0.0", port: int = 8007):
    """Fonction appelée par main1.py pour lancer ce serveur en tâche de fond"""
    global bridge_server
    config = uvicorn.Config(app, host=host, port=port, log_level="info")
    bridge_server = uvicorn.Server(config)
    logger.info(f"Démarrage du Bridge Git sur {port}...")
    await bridge_server.serve()

if __name__ == "__main__":
    asyncio.run(start_git_client_bridge_server())