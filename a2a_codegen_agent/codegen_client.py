# # client_a2a_codegen.py
# from fastapi import FastAPI, HTTPException, status
# from pydantic import BaseModel, Field
# from typing import List, Optional, Dict, Any, Literal
# import uvicorn
# import os
# from dotenv import load_dotenv
# import json
# import asyncio
# import websockets # Pour se connecter au serveur A2A CodeGen via WebSocket
# import logging

# # Configurer le logging pour ce microservice
# logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - [ClientCodeGenBridge] %(message)s')
# logger = logging.getLogger(__name__)

# # Charger les variables d'environnement
# load_dotenv()

# # URL du VRAI serveur A2A CodeGen (celui qui est sur le port 8004)
# # Assurez-vous d'avoir A2A_CODEGEN_SERVER_WS_URL="ws://localhost:8004/ws/generate_project" dans votre .env
# CODEGEN_SERVER_WS_URL = os.getenv("A2A_CODEGEN_SERVER_WS_URL", "ws://localhost:8004/ws/generate_project")

# # Vérification critique au démarrage
# if not CODEGEN_SERVER_WS_URL:
#     logger.critical("ERREUR: A2A_CODEGEN_SERVER_WS_URL n'est pas configurée dans le fichier .env. Le client bridge ne peut pas fonctionner.")
#     # Dans un système de production, vous pourriez vouloir quitter l'application ici
#     # import sys; sys.exit(1)
#     pass # Pour l'exemple, nous continuons mais les appels échoueront

# app = FastAPI(
#     title="A2A CodeGen Local Client (WebSocket Bridge)",
#     description="Un microservice qui reçoit des requêtes HTTP du Host Agent et les transfère au A2A Code Generator Agent via WebSocket, puis renvoie la réponse agrégée.",
#     version="0.1.0"
# )

# # Modèles de données pour la requête entrante du Host Agent (HTTP POST)
# class LocalClientRequest(BaseModel):
#     task_id: str = Field(..., description="Un identifiant unique pour cette tâche de génération.")
#     prompt: str = Field(..., description="Une description détaillée du projet à générer.")
#     project_name: Optional[str] = Field("my-generated-project", description="Nom du projet.")
#     language_framework: Optional[str] = Field("any", description="Langage/framework spécifique.")
#     context: Optional[Dict[str, Any]] = None

# # Modèles de données pour les fichiers générés
# class GeneratedFileResponse(BaseModel):
#     path: str
#     content: str

# # Modèles de données pour la réponse sortante vers le Host Agent (HTTP POST)
# class LocalClientResponse(BaseModel):
#     task_id: str
#     explanation: str
#     files: List[GeneratedFileResponse]
#     status: Literal["success", "error"]
#     error_details: Optional[str] = None

# @app.post("/generate_code", response_model=LocalClientResponse, status_code=status.HTTP_200_OK)
# async def generate_code_endpoint(request: LocalClientRequest):
#     """
#     Reçoit une requête HTTP POST du Host Agent, la transfère au CodeGen Agent
#     via WebSocket, et renvoie la réponse agrégée.
#     """
#     logger.info(f"Received HTTP POST request for task_id: {request.task_id}")
#     logger.debug(f"Request payload: {request.model_dump_json(indent=2)}")

#     generated_files: List[GeneratedFileResponse] = []
#     final_explanation: str = "No explanation provided."
#     response_status: Literal["success", "error"] = "error"
#     error_details: Optional[str] = None

#     try:
#         logger.info(f"Attempting to connect to A2A CodeGen Server WS: {CODEGEN_SERVER_WS_URL}")
#         async with websockets.connect(
#             CODEGEN_SERVER_WS_URL,
#             open_timeout=15,    # Temps max pour établir la connexion
#             ping_interval=20,   # Intervalle pour envoyer des pings
#             ping_timeout=10     # Temps max pour recevoir un pong
#         ) as websocket:
#             logger.info(f"WebSocket connection established with {CODEGEN_SERVER_WS_URL}")

#             # Préparer la charge utile pour le serveur A2A CodeGen
#             codegen_payload = {
#                 "task_id": request.task_id,
#                 "prompt": request.prompt,
#                 "project_name": request.project_name,
#                 "language_framework": request.language_framework,
#                 "context": request.context if request.context is not None else {}
#             }

#             await websocket.send(json.dumps(codegen_payload))
#             logger.info(f"Task request sent to A2A CodeGen Server for task_id: {request.task_id}")

#             while True:
#                 try:
#                     # Attendre jusqu'à 10 minutes pour un message. Cela permet la longue génération.
#                     message_raw = await asyncio.wait_for(websocket.recv(), timeout=600)
#                     message_data = json.loads(message_raw)

#                     message_type = message_data.get("type")

#                     if message_type == "status":
#                         logger.info(f"[WS STATUS - {message_data.get('task_id')}] {message_data.get('message')}")
#                     elif message_type == "file":
#                         file_info = message_data.get("file")
#                         if file_info and "path" in file_info and "content" in file_info:
#                             generated_files.append(GeneratedFileResponse(
#                                 path=file_info["path"],
#                                 content=file_info["content"]
#                             ))
#                             logger.info(f"[WS FILE - {message_data.get('task_id')}] Received file: {file_info['path']} ({message_data.get('file_index')}/{message_data.get('total_files')})")
#                         else:
#                             logger.warning(f"[WS WARNING - {message_data.get('task_id')}] 'file' message missing 'path' or 'content': {message_data}")
#                     elif message_type == "completion":
#                         final_explanation = message_data.get("final_explanation", "Code generation completed.")
#                         response_status = "success"
#                         logger.info(f"[WS COMPLETION - {message_data.get('task_id')}] {message_data.get('message')}")
#                         break # Terminer la boucle après la complétion
#                     elif message_type == "error":
#                         error_message = message_data.get('message', 'Unknown error from CodeGen Agent.')
#                         error_details = message_data.get('details', 'No further details.')
#                         logger.error(f"[WS ERROR - {message_data.get('task_id')}] {error_message} - Details: {error_details}")
#                         response_status = "error"
#                         break # Terminer la boucle en cas d'erreur
#                     else:
#                         logger.warning(f"[WS UNKNOWN - {message_data.get('task_id')}] Message type inconnu: {message_type}, Data: {message_data}")

#                 except asyncio.TimeoutError:
#                     error_message = f"Timeout (10min) while waiting for response from A2A CodeGen Server for task {request.task_id}."
#                     logger.error(error_message)
#                     error_details = error_message
#                     response_status = "error"
#                     break
#                 except websockets.exceptions.ConnectionClosed as e:
#                     error_message = f"WebSocket connection to A2A CodeGen Server closed unexpectedly: code={e.code}, reason={e.reason}"
#                     logger.error(error_message)
#                     error_details = error_message
#                     response_status = "error"
#                     break
#                 except json.JSONDecodeError as e:
#                     error_message = f"Failed to decode JSON from A2A CodeGen Server: {e}. Raw message: {message_raw}"
#                     logger.error(error_message)
#                     error_details = error_message
#                     response_status = "error"
#                     break
#                 except Exception as e:
#                     error_message = f"An unexpected error occurred while processing A2A CodeGen Server response: {e}"
#                     logger.error(error_message, exc_info=True)
#                     error_details = error_message
#                     response_status = "error"
#                     break

#     except ConnectionRefusedError:
#         error_message = f"Local Client: Connection refused. Is A2A CodeGen Server running on {CODEGEN_SERVER_WS_URL.replace('ws://', 'http://')}?"
#         logger.critical(error_message)
#         error_details = error_message
#         response_status = "error"
#     except websockets.exceptions.InvalidURI:
#         error_message = f"Local Client: Invalid WebSocket URI: {CODEGEN_SERVER_WS_URL}. Check A2A_CODEGEN_SERVER_WS_URL in .env"
#         logger.critical(error_message)
#         error_details = error_message
#         response_status = "error"
#     except Exception as e:
#         error_message = f"Local Client: Failed to connect to A2A CodeGen Server: {e}"
#         logger.critical(error_message, exc_info=True)
#         error_details = error_message
#         response_status = "error"

#     # Construire la réponse HTTP finale pour le Host Agent
#     response_payload = LocalClientResponse(
#         task_id=request.task_id,
#         explanation=final_explanation,
#         files=generated_files,
#         status=response_status,
#         error_details=error_details
#     )
#     logger.info(f"Returning HTTP response for task_id: {request.task_id} with status: {response_status}")
#     return response_payload

# if __name__ == "__main__":
#     # Ce client "pont" doit être exécuté sur un port différent de l'orchestrateur (Host Agent)
#     uvicorn.run(app, host="0.0.0.0", port=8006)
# client_a2a_codegen.py

# import asyncio
# import websockets
# import json
# import os
# import sys
# import logging
# import uvicorn
# from fastapi import FastAPI, HTTPException, status
# from pydantic import BaseModel, Field
# from typing import List, Optional, Dict, Any, Literal
# from dotenv import load_dotenv

# logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - [ClientCodeGenBridge] %(message)s')
# logger = logging.getLogger(__name__)

# load_dotenv()

# CODEGEN_SERVER_WS_URL = os.getenv("A2A_CODEGEN_SERVER_WS_URL", "ws://localhost:8004/ws/generate_project")

# if not CODEGEN_SERVER_WS_URL:
#     logger.critical("ERREUR: A2A_CODEGEN_SERVER_WS_URL n'est pas configurée dans le fichier .env. Le client bridge ne peut pas fonctionner.")
#     sys.exit(1)

# # Modèles de données (inchangés)
# class LocalClientRequest(BaseModel):
#     task_id: str = Field(..., description="Un identifiant unique pour cette tâche de génération.")
#     prompt: str = Field(..., description="Une description détaillée du projet à générer.")
#     project_name: Optional[str] = Field("my-generated-project", description="Nom du projet.")
#     language_framework: Optional[str] = Field("any", description="Langage/framework spécifique.")
#     context: Optional[Dict[str, Any]] = None # Le contexte devrait contenir 'relevant_files'

# class GeneratedFileResponse(BaseModel):
#     path: str
#     content: str

# class LocalClientResponse(BaseModel):
#     task_id: str
#     explanation: str
#     files: List[GeneratedFileResponse]
#     status: Literal["success", "error"]
#     error_details: Optional[str] = None

# app = FastAPI(
#     title="A2A CodeGen Local Client (WebSocket Bridge)",
#     description="Un microservice qui reçoit des requêtes HTTP du Host Agent et les transfère au A2A Code Generator Agent via WebSocket, puis renvoie la réponse agrégée.",
#     version="0.1.0"
# )

# # Variable globale pour stocker l'instance du serveur Uvicorn du client bridge
# # Ceci est nécessaire pour pouvoir l'arrêter proprement lors de l'arrêt du Host Agent.
# bridge_server: Optional[uvicorn.Server] = None

# @app.post("/generate_code", response_model=LocalClientResponse, status_code=status.HTTP_200_OK)
# async def generate_code_endpoint(request: LocalClientRequest):
#     logger.info(f"Received HTTP POST request for task_id: {request.task_id}")
#     logger.debug(f"Request payload: {request.model_dump_json(indent=2)}")

#     generated_files: List[GeneratedFileResponse] = []
#     final_explanation: str = "No explanation provided."
#     response_status: Literal["success", "error"] = "error"
#     error_details: Optional[str] = None

#     try:
#         logger.info(f"Attempting to connect to A2A CodeGen Server WS: {CODEGEN_SERVER_WS_URL}")
#         async with websockets.connect(
#             CODEGEN_SERVER_WS_URL,
#             open_timeout=15,
#             ping_interval=20,
#             ping_timeout=10
#         ) as websocket:
#             logger.info(f"WebSocket connection established with {CODEGEN_SERVER_WS_URL}")

#             # Le dictionnaire 'context' est déjà passé dans la requête HTTP.
#             # S'assurer qu'il est bien un dictionnaire s'il est None.
#             codegen_payload = {
#                 "task_id": request.task_id,
#                 "prompt": request.prompt,
#                 "project_name": request.project_name,
#                 "language_framework": request.language_framework,
#                 "context": request.context if request.context is not None else {"relevant_files": []} # <-- Correction ici
#             }

#             await websocket.send(json.dumps(codegen_payload))
#             logger.info(f"Task request sent to A2A CodeGen Server for task_id: {request.task_id}")

#             while True:
#                 try:
#                     message_raw = await asyncio.wait_for(websocket.recv(), timeout=600)
#                     message_data = json.loads(message_raw)

#                     message_type = message_data.get("type")

#                     if message_type == "status":
#                         logger.info(f"[WS STATUS - {message_data.get('task_id')}] {message_data.get('message')}")
#                     elif message_type == "file":
#                         file_info = message_data.get("file")
#                         if file_info and "path" in file_info and "content" in file_info:
#                             generated_files.append(GeneratedFileResponse(
#                                 path=file_info["path"],
#                                 content=file_info["content"]
#                             ))
#                             logger.info(f"[WS FILE - {message_data.get('task_id')}] Received file: {file_info['path']} ({message_data.get('file_index')}/{message_data.get('total_files')})")
#                         else:
#                             logger.warning(f"[WS WARNING - {message_data.get('task_id')}] 'file' message missing 'path' or 'content': {message_data}")
#                     elif message_type == "completion":
#                         final_explanation = message_data.get("final_explanation", "Code generation completed.")
#                         response_status = "success"
#                         logger.info(f"[WS COMPLETION - {message_data.get('task_id')}] {message_data.get('message')}")
#                         break
#                     elif message_type == "error":
#                         error_message = message_data.get('message', 'Unknown error from CodeGen Agent.')
#                         error_details = message_data.get('details', 'No further details.')
#                         logger.error(f"[WS ERROR - {message_data.get('task_id')}] {error_message} - Details: {error_details}")
#                         response_status = "error"
#                         break
#                     else:
#                         logger.warning(f"[WS UNKNOWN - {message_data.get('task_id')}] Message type inconnu: {message_type}, Data: {message_data}")

#                 except asyncio.TimeoutError:
#                     error_message = f"Timeout (10min) while waiting for response from A2A CodeGen Server for task {request.task_id}."
#                     logger.error(error_message)
#                     error_details = error_message
#                     response_status = "error"
#                     break
#                 except websockets.exceptions.ConnectionClosed as e:
#                     error_message = f"WebSocket connection to A2A CodeGen Server closed unexpectedly: code={e.code}, reason={e.reason}"
#                     logger.error(error_message)
#                     error_details = error_message
#                     response_status = "error"
#                     break
#                 except json.JSONDecodeError as e:
#                     error_message = f"Failed to decode JSON from A2A CodeGen Server: {e}. Raw message: {message_raw}"
#                     logger.error(error_message)
#                     error_details = error_message
#                     response_status = "error"
#                     break
#                 except Exception as e:
#                     error_message = f"An unexpected error occurred while processing A2A CodeGen Server response: {e}"
#                     logger.error(error_message, exc_info=True)
#                     error_details = error_message
#                     response_status = "error"
#                     break

#     except ConnectionRefusedError:
#         error_message = f"Local Client: Connection refused. Is A2A CodeGen Server running on {CODEGEN_SERVER_WS_URL.replace('ws://', 'http://')}?"
#         logger.critical(error_message)
#         error_details = error_message
#         response_status = "error"
#     except websockets.exceptions.InvalidURI:
#         error_message = f"Local Client: Invalid WebSocket URI: {CODEGEN_SERVER_WS_URL}. Check A2A_CODEGEN_SERVER_WS_URL in .env"
#         logger.critical(error_message)
#         error_details = error_message
#         response_status = "error"
#     except Exception as e:
#         error_message = f"Local Client: Failed to connect to A2A CodeGen Server: {e}"
#         logger.critical(error_message, exc_info=True)
#         error_details = error_message
#         response_status = "error"

#     response_payload = LocalClientResponse(
#         task_id=request.task_id,
#         explanation=final_explanation,
#         files=generated_files,
#         status=response_status,
#         error_details=error_details
#     )
#     logger.info(f"Returning HTTP response for task_id: {request.task_id} with status: {response_status}")
#     return response_payload

# async def start_client_bridge_server(host: str = "0.0.0.0", port: int = 8006):
#     global bridge_server
#     config = uvicorn.Config(app, host=host, port=port, log_level="info", lifespan="on")
#     bridge_server = uvicorn.Server(config)
#     logger.info(f"A2A CodeGen Local Client (bridge) starting on {host}:{port}...")
#     await bridge_server.serve()
#     logger.info(f"A2A CodeGen Local Client (bridge) on {host}:{port} has shut down.")

import asyncio
import httpx # Gardé pour d'autres usages potentiels, mais plus pour l'appel au CodeGen Server
import json
import logging
import os
import sys
import uvicorn
from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any, Literal
from dotenv import load_dotenv

import websockets # Import the websockets library
import websockets.exceptions as ws_exceptions # Pour la gestion des exceptions spécifiques aux websockets

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - [ClientCodeGenBridge] %(message)s')
logger = logging.getLogger(__name__)

load_dotenv()

# --- URL du *VRAI* CodeGen Agent Server (WebSocket) ---
# CORRECTION: Le serveur CodeGen réel utilise un endpoint WebSocket.
# Assurez-vous que le chemin est correct pour votre implémentation du serveur CodeGen.
# Exemple: ws://localhost:8004/ws/generate_project
CODEGEN_AGENT_SERVER_WS_URL = os.getenv("A2A_CODEGEN_AGENT_SERVER_WS_URL", "ws://localhost:8004/ws/generate_project")

if not CODEGEN_AGENT_SERVER_WS_URL.startswith("ws://") and not CODEGEN_AGENT_SERVER_WS_URL.startswith("wss://"):
    logger.critical("ERREUR: A2A_CODEGEN_AGENT_SERVER_WS_URL doit commencer par 'ws://' ou 'wss://'.")
    sys.exit(1)

if not CODEGEN_AGENT_SERVER_WS_URL:
    logger.critical("ERREUR: A2A_CODEGEN_AGENT_SERVER_WS_URL n'est pas configurée dans le fichier .env. Le client bridge ne peut pas fonctionner.")
    sys.exit(1)

# --- Modèles de Requête et Réponse (compatibles avec le Host Agent) ---
class FileContent(BaseModel):
    path: str
    content: str

class CodeGenAgentRequestFromHost(BaseModel):
    task_id: str
    prompt: Optional[str] = None
    project_name: Optional[str] = "my-generated-project"
    language_framework: Optional[str] = "any"
    type: Literal['fullstack_project', 'frontend_only', 'backend_only', 'api_spec_only', 'readme', 'ci_cd_workflow', 'tests', 'dockerfile', 'kubernetes_config', 'modify_file', 'add_file']
    file_path: Optional[str] = None
    current_content: Optional[str] = None
    description: Optional[str] = None
    context: Optional[List[FileContent]] = None

class CodeGenAgentResponseToHost(BaseModel):
    status: Literal["success", "error", "in_progress"]
    explanation: str
    files: Optional[List[Dict[str, str]]] = None
    error_details: Optional[str] = None

# --- Modèles de Requête pour le *VRAI* CodeGen Agent Server via WebSocket ---
# Ces modèles doivent correspondre à ceux définis dans votre `a2a-codegen-001.py`
class WSClientTaskRequest(BaseModel):
    task_id: str = Field(..., description="Un identifiant unique pour cette tâche de génération.")
    prompt: str = Field(..., description="Une description détaillée du projet à générer.")
    project_name: str = Field("my-generated-project", description="Optionnel: Un nom pour le projet.")
    language_framework: str = Field("any", description="Optionnel: Langage/framework spécifique (ex: 'Python Flask', 'Node.js Express').")
    context: Optional[Dict[str, Any]] = None # Le serveur peut gérer un dict Any pour le contexte

class WSServerFileMessage(BaseModel):
    type: Literal["file"]
    task_id: str
    file: Dict[str, str] = Field(..., description="{path: '...', content: '...'}")
    explanation_part: Optional[str] = Field(None, description="Partie de l'explication du projet.")
    file_index: int
    total_files: int

class WSServerCompletionMessage(BaseModel):
    type: Literal["completion"]
    task_id: str
    message: str = "Génération du projet terminée."
    final_explanation: Optional[str] = Field(None, description="L'explication finale du projet généré.")

class WSServerErrorMessage(BaseModel):
    type: Literal["error"]
    task_id: str
    message: str
    details: Optional[str] = None

class WSServerStatusMessage(BaseModel):
    type: Literal["status"]
    task_id: str
    message: str

# --- Initialisation de l'Application FastAPI du Bridge ---
app = FastAPI(
    title="A2A CodeGen Local Client (WebSocket Bridge)",
    description="Un microservice qui reçoit des requêtes CodeGen détaillées du Host Agent et les adapte à l'API WebSocket du CodeGen Agent Server.",
    version="0.1.3"
)

bridge_server: Optional[uvicorn.Server] = None

# --- Endpoint FastAPI du Bridge (HTTP POST pour recevoir de Host Agent) ---
@app.post("/generate_code", response_model=CodeGenAgentResponseToHost, status_code=status.HTTP_200_OK)
async def generate_code_endpoint(request_from_host: CodeGenAgentRequestFromHost):
    logger.info(f"Received CodeGen request from Host Agent for task_id: {request_from_host.task_id}, type: {request_from_host.type}")
    logger.debug(f"Raw request payload from Host Agent: {request_from_host.model_dump_json(indent=2, exclude_unset=True)}")

    final_response_status = "error"
    final_explanation = "Une erreur inattendue est survenue."
    final_files: List[Dict[str, str]] = []
    final_error_details: Optional[str] = None
    
    # Pour collecter les fichiers de manière agnostique au statut "completion"
    received_files_map: Dict[str, Dict[str, str]] = {} 

    try:
        logger.info(f"Adapting request for Real CodeGen Agent Server (WebSocket) at: {CODEGEN_AGENT_SERVER_WS_URL}")

        # --- Logique d'adaptation de la requête ---
        # Combinez les champs 'prompt' et 'description' de manière intelligente.
        adapted_prompt_parts = []
        if request_from_host.description:
            adapted_prompt_parts.append(request_from_host.description)
        elif request_from_host.prompt:
            adapted_prompt_parts.append(request_from_host.prompt)
        
        if request_from_host.type == 'add_file' and request_from_host.file_path:
            adapted_prompt_parts.append(f"The task is to create a new file at path '{request_from_host.file_path}'.")
        elif request_from_host.type == 'modify_file' and request_from_host.file_path:
            adapted_prompt_parts.append(f"The task is to modify the existing file at path '{request_from_host.file_path}'.")
            if request_from_host.current_content:
                adapted_prompt_parts.append(f"The current content of the file is:\n```\n{request_from_host.current_content}\n```")
        elif request_from_host.type == 'readme':
            adapted_prompt_parts.append(f"The task is to generate a README.md file.")
        elif request_from_host.type == 'fullstack_project' or request_from_host.type == 'frontend_only' or request_from_host.type == 'backend_only':
            adapted_prompt_parts.append(f"The task is to generate a {request_from_host.type.replace('_',' ')} project.")

        if request_from_host.context:
            adapted_prompt_parts.append("Consider the following existing project files for additional context:")
            for file_data in request_from_host.context:
                content_preview = file_data.content
                if len(content_preview) > 200:
                    content_preview = content_preview[:190] + "...\n(truncated content)"
                adapted_prompt_parts.append(f"- File `{file_data.path}`:\n```\n{content_preview}\n```")
            adapted_prompt_parts.append("--- End of contextual files ---")

        final_adapted_prompt = "\n".join(adapted_prompt_parts).strip()
        if not final_adapted_prompt:
            raise ValueError(f"No valid prompt could be generated from the CodeGen request parameters for type '{request_from_host.type}'.")

        # Prépare le payload pour le *vrai* CodeGen Agent Server (WebSocket)
        # Assurez-vous que le champ 'context' est un dictionnaire si le serveur l'attend ainsi.
        # Ici, nous le faisons correspondre à la définition du serveur (Dict[str, Any]).
        payload_for_real_codegen_server = WSClientTaskRequest(
            task_id=request_from_host.task_id,
            prompt=final_adapted_prompt,
            project_name=request_from_host.project_name,
            language_framework=request_from_host.language_framework,
            context={"files": [f.model_dump() for f in request_from_host.context]} if request_from_host.context else None
        )
        
        logger.debug(f"Payload sent to real CodeGen Agent Server (WS): {payload_for_real_codegen_server.model_dump_json(indent=2, exclude_unset=True)}")

        # --- Connexion WebSocket au serveur CodeGen réel ---
        # `open_timeout` pour l'établissement de la connexion
        async with websockets.connect(CODEGEN_AGENT_SERVER_WS_URL, open_timeout=30) as websocket:
            logger.info(f"WebSocket connection established to {CODEGEN_AGENT_SERVER_WS_URL}")
            
            # Envoyer la requête JSON
            await websocket.send(payload_for_real_codegen_server.model_dump_json(exclude_unset=True))
            logger.info(f"Request sent over WebSocket for task_id: {request_from_host.task_id}")

            # Collecter les réponses du stream
            while True:
                try:
                    # `timeout` pour la réception de chaque message après la connexion
                    message_raw = await asyncio.wait_for(websocket.recv(), timeout=600) # Timeout de 10 minutes pour la réception
                    if isinstance(message_raw, bytes): # S'assurer que le message est du texte
                        message_raw = message_raw.decode('utf-8')

                    logger.debug(f"Received WS message: {message_raw[:200]}...") # Log partiel du message
                    
                    ws_response_data = json.loads(message_raw)
                    
                    # Tenter de parser les différents types de messages
                    if ws_response_data.get("type") == "file":
                        file_message = WSServerFileMessage(**ws_response_data)
                        received_files_map[file_message.file["path"]] = file_message.file
                        logger.info(f"Received file: {file_message.file['path']} (Total: {file_message.file_index}/{file_message.total_files})")
                        
                    elif ws_response_data.get("type") == "status":
                        status_message = WSServerStatusMessage(**ws_response_data)
                        logger.info(f"Status update: {status_message.message}")

                    elif ws_response_data.get("type") == "completion":
                        completion_message = WSServerCompletionMessage(**ws_response_data)
                        final_response_status = "success"
                        final_explanation = completion_message.final_explanation or completion_message.message
                        logger.info(f"Completion message: {final_explanation}")
                        break # La tâche est terminée
                    
                    elif ws_response_data.get("type") == "error":
                        error_message = WSServerErrorMessage(**ws_response_data)
                        final_response_status = "error"
                        final_explanation = error_message.message
                        final_error_details = error_message.details
                        logger.error(f"Error message from server: {final_explanation} - Details: {final_error_details}")
                        break # Erreur, arrêter le traitement
                    else:
                        logger.warning(f"Received unknown WS message type: {ws_response_data.get('type')}. Full message: {message_raw}")

                except asyncio.TimeoutError:
                    error_detail = "Timeout while waiting for response from CodeGen Agent Server (WebSocket)."
                    logger.error(error_detail)
                    final_explanation = "Timeout du serveur CodeGen."
                    final_error_details = error_detail
                    break
                except json.JSONDecodeError as e:
                    error_detail = f"Received non-JSON or invalid JSON message from CodeGen Agent Server (WS): {message_raw}. Error: {e}"
                    logger.error(error_detail, exc_info=True)
                    final_explanation = "Réponse non-JSON du serveur CodeGen (WS)."
                    final_error_details = error_detail
                    break
                except ws_exceptions.ConnectionClosedOK:
                    logger.info("WebSocket connection closed by server (normal closure).")
                    break # La connexion a été fermée normalement
                except ws_exceptions.ConnectionClosed as e:
                    error_detail = f"WebSocket connection closed unexpectedly: {e}"
                    logger.error(error_detail, exc_info=True)
                    final_explanation = f"Connexion WebSocket fermée de manière inattendue: {e.code} {e.reason}"
                    final_error_details = error_detail
                    break
                except Exception as e:
                    error_detail = f"An unexpected error occurred while processing WebSocket messages: {e}"
                    logger.error(error_detail, exc_info=True)
                    final_explanation = "Erreur inattendue lors de la réception des messages WS."
                    final_error_details = error_detail
                    break

    except ws_exceptions.InvalidURI as e:
        error_detail = f"URI WebSocket invalide: {CODEGEN_AGENT_SERVER_WS_URL}. Erreur: {e}"
        logger.critical(error_detail, exc_info=True)
        final_explanation = "URI WebSocket invalide."
        final_error_details = error_detail
    except ws_exceptions.WebSocketException as e:
        error_detail = f"Erreur de connexion WebSocket au serveur CodeGen réel à {CODEGEN_AGENT_SERVER_WS_URL}. Est-il en cours d'exécution? Erreur: {e}"
        logger.error(error_detail, exc_info=True)
        final_explanation = f"Échec de connexion au serveur CodeGen via WebSocket: {e}"
        final_error_details = error_detail
    except ValueError as ve:
        error_detail = f"Erreur de logique d'adaptation de requête : {ve}"
        logger.error(error_detail, exc_info=True)
        final_explanation = f"Échec de préparation de requête: {ve}"
        final_error_details = error_detail
    except Exception as e:
        error_detail = f"Une erreur inattendue est survenue lors de l'appel du CodeGen Agent (via bridge) : {e}"
        logger.error(error_detail, exc_info=True)
        final_explanation = "Erreur interne du client bridge CodeGen."
        final_error_details = error_detail

    # Convertir le dictionnaire de fichiers en liste pour la réponse finale
    final_files = list(received_files_map.values())

    # Si aucun fichier n'a été produit mais qu'il n'y a pas eu d'erreur explicite
    if not final_files and final_response_status == "success":
        final_explanation = final_explanation or "La génération de code est terminée, mais aucun fichier n'a été produit par le serveur CodeGen."

    return CodeGenAgentResponseToHost(
        status=final_response_status,
        explanation=final_explanation,
        files=final_files,
        error_details=final_error_details
    )

# --- Fonction pour démarrer le serveur du client bridge ---
async def start_client_bridge_server(host: str = "0.0.0.0", port: int = 8006):
    """
    Démarre le serveur FastAPI du client bridge CodeGen.
    """
    global bridge_server
    config = uvicorn.Config(app, host=host, port=port, log_level="info", lifespan="on")
    bridge_server = uvicorn.Server(config)
    logger.info(f"A2A CodeGen Local Client (bridge) starting on {host}:{port}...")
    await bridge_server.serve()
    logger.info(f"A2A CodeGen Local Client (bridge) on {host}:{port} has shut down.")

if __name__ == "__main__":
    asyncio.run(start_client_bridge_server())