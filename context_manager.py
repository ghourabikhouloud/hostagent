# # host_agent/context_manager.py
# import logging

# from typing import Dict, Any, List, Optional

# from fastapi import logger
# logger = logging.getLogger(__name__)

# class ContextManager:
#     """
#     Gère le contexte pour différentes sessions. Chaque session a son historique
#     de conversation, des résultats intermédiaires et une liste de fichiers pertinents.
#     """
#     def __init__(self):
#         # Stores context per session_id. Each session's context will be a dict.
#         # { session_id: {
#         #     "conversation_history": [ {role: "user", content: "..."}, ... ],
#         #     "intermediate_results": {...},
#         #     "relevant_files": [ { "path": "...", "content": "..." }, ... ]
#         # }}
#         self._contexts: Dict[str, Dict[str, Any]] = {}

#     def get_context(self, session_id: str) -> Dict[str, Any]:
#         """Retrieves or initializes the context for a given session ID."""
#         if session_id not in self._contexts:
#             self._contexts[session_id] = {
#                 "conversation_history": [],
#                 "intermediate_results": {}, # For results within a single task execution
#                 "relevant_files": []       # Nouvelle section pour les fichiers de contexte
#             }
#         return self._contexts[session_id]

#     def add_message_to_history(self, session_id: str, role: str, content: str):
#         """Adds a message to the conversation history of a session."""
#         session_context = self.get_context(session_id)
#         session_context["conversation_history"].append({"role": role, "content": content})

#     def get_conversation_history(self, session_id: str) -> List[Dict[str, str]]:
#         """Retrieves the full conversation history for a session."""
#         return self.get_context(session_id)["conversation_history"]

#     def update_intermediate_results(self, session_id: str, key: str, value: Any):
#         """Updates intermediate results for the current task within a session."""
#         self.get_context(session_id)["intermediate_results"][key] = value

#     def clear_intermediate_results(self, session_id: str):
#         """Clears intermediate results for a session (typically after a task is complete)."""
#         if session_id in self._contexts:
#             self._contexts[session_id]["intermediate_results"] = {}

#     def add_file_to_context(self, session_id: str, file_path: str, file_content: str):
#         """
#         AJOUTÉ: Ajoute un fichier avec son contenu au contexte pertinent pour une session.
#         Ceci est la méthode manquante.

#         """
#         logger.debug(f"Fichier '{file_path}' ajouté au contexte de la session '{session_id}'.") # Cette ligne devrait fonctionner maintenant

#         session_context = self.get_context(session_id)
#         # Éviter les doublons si le même fichier est ajouté plusieurs fois
#         for file in session_context["relevant_files"]:
#             if file["path"] == file_path:
#                 file["content"] = file_content # Mettre à jour le contenu s'il existe
#                 return
#         session_context["relevant_files"].append({"path": file_path, "content": file_content})
#         logger.debug(f"Fichier '{file_path}' ajouté au contexte de la session '{session_id}'.")

#     def get_context_payload_for_codegen_agent(self, session_id: str) -> Dict[str, Any]:
#         """
#         Prépare la charge utile du dictionnaire 'context' attendue par le serveur codegen.
#         """
#         session_context = self.get_context(session_id)
#         return {
#             "relevant_files": session_context["relevant_files"]
#             # Ajoutez d'autres éléments de contexte ici si votre serveur codegen les attend.
#             # Pour l'instant, seul 'relevant_files' est explicitement mentionné.
#         }

#     def clear_session(self, session_id: str):
#         """Clears all context for a given session ID."""
#         if session_id in self._contexts:
#             del self._contexts[session_id]
import logging
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)

class ContextManager:
    def __init__(self):
        self._sessions: Dict[str, Dict[str, Any]] = {}
        logger.info("ContextManager initialisé.")

    def _initialize_session_data(self, session_id: str) -> Dict[str, Any]:
        """Initialise la structure de données pour une nouvelle session."""
        if session_id not in self._sessions:
            self._sessions[session_id] = {
                "conversation_history": [],
                "intermediate_results": {},
                "generated_files": [],
                "project_context": None # Initialisation du contexte du projet
            }
            logger.debug(f"Données de session initialisées pour l'ID: {session_id}")
        return self._sessions[session_id]

    def get_context(self, session_id: str) -> Dict[str, Any]:
        """Récupère tout le contexte pour une session, en l'initialisant si nécessaire."""
        return self._initialize_session_data(session_id)

    def add_message_to_history(self, session_id: str, role: str, content: str):
        session_data = self.get_context(session_id)
        session_data["conversation_history"].append({"role": role, "content": content})
        logger.debug(f"Message ajouté à l'historique de la session {session_id} (rôle: {role})")

    def update_intermediate_results(self, session_id: str, key: str, value: Any):
        session_data = self.get_context(session_id)
        session_data["intermediate_results"][key] = value
        logger.debug(f"Résultat intermédiaire '{key}' mis à jour pour la session {session_id}")

    def clear_intermediate_results(self, session_id: str):
        session_data = self.get_context(session_id)
        session_data["intermediate_results"] = {}
        logger.debug(f"Résultats intermédiaires effacés pour la session {session_id}")

    def add_file_to_context(self, session_id: str, filename: str, content: str):
        session_data = self.get_context(session_id)
        session_data["generated_files"].append({"path": filename, "content": content})
        logger.debug(f"Fichier généré '{filename}' ajouté au contexte de la session {session_id}")

    def clear_session(self, session_id: str):
        if session_id in self._sessions:
            del self._sessions[session_id]
            logger.info(f"Session {session_id} et son contexte effacés.")

    # --- NOUVELLES MÉTHODES POUR LE CONTEXTE DU PROJET ---
    def set_project_context(self, session_id: str, context_data: Dict[str, Any]):
        """Définit le contexte du projet (root et fichiers) pour une session."""
        session_data = self.get_context(session_id)
        session_data["project_context"] = context_data
        logger.info(f"Contexte du projet défini pour la session {session_id}. Root: {context_data.get('projectRoot')}, Fichiers: {len(context_data.get('files', []))}")
        
    def get_project_context(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Récupère le contexte du projet pour une session."""
        session_data = self.get_context(session_id)
        return session_data.get("project_context")