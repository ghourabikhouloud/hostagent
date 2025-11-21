# # host_agent/llm_provider.py

# import os
# import json
# import logging
# import google.generativeai as genai
# from typing import Dict, Any, Optional, List

# logging.basicConfig(level=logging.INFO)
# logger = logging.getLogger(__name__)

# class LLMProvider:
#     def __init__(self, api_key: Optional[str] = None, model_name: str = "gemini-pro"):
#         self.api_key = api_key if api_key else os.getenv("GEMINI_API_KEY")
#         if not self.api_key:
#             raise ValueError("GEMINI_API_KEY not found. Please set it as an environment variable or pass it to LLMProvider.")
        
#         genai.configure(api_key=self.api_key)
        
#         try:
#             self.model = genai.GenerativeModel(model_name)
#             self._chat_sessions: Dict[str, genai.ChatSession] = {} 
#             logger.info(f"LLMProvider initialized successfully with model: {model_name}")
            
#         except Exception as e:
#             logger.critical(f"FATAL ERROR: Failed to initialize GenerativeModel '{model_name}'. Reason: {e}")
#             logger.critical("Please ensure the model name is correct, your GEMINI_API_KEY is valid, and the model is available in your region.")
#             raise ValueError(f"Failed to initialize LLM with model '{model_name}'. Check logs for exact error.")

#     def _get_chat_session(self, session_id: str) -> genai.ChatSession:
#         """Retrieves or creates a chat session for a given session ID."""
#         if session_id not in self._chat_sessions:
#             self._chat_sessions[session_id] = self.model.start_chat(history=[])
#             logger.info(f"New chat session created for {session_id}")
#         return self._chat_sessions[session_id]

#     async def determine_action_plan(self, user_prompt: str, session_id: str) -> Dict[str, Any]:
#         """
#         Uses LLM to determine which agents are needed and their parameters.
#         The LLM is expected to return a JSON object.
#         """
#         chat_session = self._get_chat_session(session_id)

#         orchestration_prompt_template = """
#         You are an AI orchestrator. Your task is to analyze the user's request and determine
#         a sequence of actions, specifically identifying which specialized agents need to be called
#         and what parameters to pass to them.

#         Available agents:
#         - a2a_codegen_agent (URL: {{A2A_CODEGEN_AGENT_URL}}): Generates client/server code, README, or other code snippets.
#             Parameters:
#                 - type: 'client_server', 'readme', 'ci_cd_workflow', 'tests'
#                 - language: 'python', 'java', 'go', etc.
#                 - description: A detailed description of the code to generate.
#                 - api_spec (optional): For client/server, an OpenAPI/gRPC spec.
#         - git_agent (URL: {{GIT_AGENT_URL}}): Interacts with Git repositories (create, commit, push).
#             Parameters:
#                 - action: 'create_repo', 'commit_files', 'push_branch', 'get_repo_files'
#                 - repo_name: Name of the repository.
#                 - repo_url (optional): URL of the repository for commit/push.
#                 - files (optional): A dictionary where keys are filenames and values are file contents.
#                 - commit_message (optional): Message for the commit.
#                 - private (optional): boolean, whether the repo should be private (for create_repo, default true).
#                 - branch (optional): branch name (default 'main').
#         - uml_agent (URL: {{UML_AGENT_URL}}): Generates UML diagrams.
#             Parameters:
#                 - type: 'class', 'sequence', 'activity'
#                 - description: A description of the diagram to generate.
#                 - code (optional): Source code to analyze for diagram generation.
#         - ci_cd_agent (URL: {{CI_CD_AGENT_URL}}): Manages CI/CD pipelines.
#             Parameters:
#                 - action: 'create_workflow', 'trigger_build', 'get_workflow_status'
#                 - repo_url: URL of the repository.
#                 - workflow_name: Name of the workflow file (e.g., 'main.yml').
#                 - workflow_content (optional): The YAML content of the workflow file.
#                 - trigger_event (optional): 'push', 'pull_request', 'manual'.

#         Your output MUST be a JSON array of action objects. Each action object
#         must contain at least 'agent' and 'parameters'. If an agent's output is
#         needed by a subsequent agent, indicate this using a placeholder like
#         `{{prev_agent_output_key.field}}`.
        
#         Example JSON output:
#         [
#             {{
#                 "agent": "a2a_codegen_agent",
#                 "parameters": {{
#                     "type": "client_server",
#                     "language": "python",
#                     "description": "A simple 'Hello World' API with a client and server."
#                 }},
#                 "output_key": "generated_code"
#             }},
#             {{
#                 "agent": "git_agent",
#                 "parameters": {{
#                     "action": "create_repo",
#                     "repo_name": "my-hello-world-api",
#                     "private": true
#                 }},
#                 "output_key": "repo_details"
#             }},
#             {{
#                 "agent": "git_agent",
#                 "parameters": {{
#                     "action": "commit_files",
#                     "repo_url": "{{repo_details.url}}",
#                     "files": {{
#                         "client.py": "{{generated_code.client_py_content}}",
#                         "server.py": "{{generated_code.server_py_content}}",
#                         "requirements.txt": "{{generated_code.requirements_txt_content}}",
#                         "README.md": "{{generated_code.readme_md_content}}"
#                     }},
#                     "commit_message": "Initial commit: Hello World API, client, server, and README."
#                 }},
#                 "output_key": "commit_status"
#             }}
#         ]
        
#         If the user's request is a greeting or does not require agent interaction, respond with a simple conversational JSON: {{"response": "Your conversational response here."}}
        
#         User's Request: {user_prompt}
#         Respond only with the JSON array or conversational JSON. Do not add any conversational text outside the JSON.
#         """
        
#         full_prompt = orchestration_prompt_template.format(user_prompt=user_prompt)
        
#         logger.info(f"Determining action plan for session {session_id} with prompt: {user_prompt}")
        
#         try:
#             response = await chat_session.send_message_async(
#                 full_prompt,
#                 generation_config=genai.types.GenerationConfig(temperature=0.0) # Low temperature for structured output
#             )
#             response_text = response.text.strip()
#             logger.info(f"Raw LLM response for action plan: {response_text}")

#             # --- NOUVEAU : Nettoyage de la réponse LLM ---
#             # Supprime les délimiteurs de bloc de code Markdown si présents
#             if response_text.startswith('```json'):
#                 response_text = response_text.lstrip('```json').rstrip('```').strip()
#             # --- FIN NOUVEAU ---

#             if response_text.startswith('{') and '"response"' in response_text:
#                 return json.loads(response_text)
#             else:
#                 action_plan = json.loads(response_text)
#                 logger.info(f"Action plan determined for {session_id}: {action_plan}")
#                 return {"action_plan": action_plan}
#         except json.JSONDecodeError as e:
#             logger.error(f"LLM response was not valid JSON for session {session_id} (after stripping Markdown): {response_text}. Error: {e}")
#             return {"error": "Failed to parse action plan from LLM.", "raw_response": response_text}
#         except Exception as e:
#             logger.error(f"Error getting LLM response for action plan for session {session_id}: {e}")
#             return {"error": f"LLM error: {e}"}

#     async def synthesize_response(self, original_prompt: str, agent_results: Dict[str, Any], session_id: str) -> str:
#         """
#         Uses LLM to synthesize a final user-friendly response based on agent results.
#         """
#         chat_session = self._get_chat_session(session_id)
        
#         synthesis_instruction = """
#         You are a helpful AI assistant. Consolidate the following results from various
#         specialized agents in response to the user's original request.
#         Present the information clearly and concisely, summarizing the actions taken and their outcomes.
#         If there are any errors or if an agent failed, mention them prominently.
        
#         Original User Request: {original_prompt}

#         Agent Execution Results (JSON):
#         {agent_results_json}
        
#         Based on the above, provide a comprehensive, user-friendly summary of what was done and the outcome.
#         """
        
#         results_json_str = json.dumps(agent_results, indent=2)
#         full_prompt = synthesis_instruction.format(
#             original_prompt=original_prompt,
#             agent_results_json=results_json_str
#         )
        
#         logger.info(f"Synthesizing final response for session {session_id}...")
#         try:
#             response = await chat_session.send_message_async(
#                 full_prompt,
#                 generation_config=genai.types.GenerationConfig(temperature=0.5) # Slightly higher temperature for more natural language
#             )
#             response_text = response.text.strip()
#             logger.info(f"Final response synthesized for {session_id}.")
#             return response_text
#         except Exception as e:
#             logger.error(f"Error synthesizing response for session {session_id}: {e}")
#             return f"An error occurred while synthesizing the response: {e}. Raw agent results: {results_json_str}"

#     @staticmethod
#     def list_available_models_info(api_key: Optional[str] = None):
#         """
#         Lists available Gemini models and their supported methods.
#         Call this directly or before initializing LLMProvider if you face model errors.
#         """
#         _api_key = api_key if api_key else os.getenv("GEMINI_API_KEY")
#         if not _api_key:
#             logger.warning("GEMINI_API_KEY not set. Cannot list models without an API key.")
#             return

#         genai.configure(api_key=_api_key)
#         logger.info("\n--- Listing available Gemini models and their supported methods ---")
#         try:
#             found_gemini_pro_candidate = False
#             for m in genai.list_models():
#                 if hasattr(m, 'supported_generation_methods') and \
#                    any(method in m.supported_generation_methods for method in ['generateContent', 'bidiGenerateContent']):
#                     logger.info(f"  Name: {m.name}")
#                     logger.info(f"  Description: {m.description}")
#                     logger.info(f"  Supported methods: {m.supported_generation_methods}")
#                     logger.info(f"  Input Token Limit: {m.input_token_limit}")
#                     logger.info("-" * 30)
#                     if 'gemini-pro' in m.name.lower() or 'gemini-1.0-pro' in m.name.lower() or 'gemini-2.5-pro' in m.name.lower() or 'gemini-flash' in m.name.lower():
#                         found_gemini_pro_candidate = True
            
#             if not found_gemini_pro_candidate:
#                 logger.warning("No suitable 'gemini-pro' or 'gemini-flash' model supporting 'generateContent' was found in the list.")
#                 logger.warning("Please ensure your Google Cloud project has access to these models and your region supports them.")
#         except Exception as e:
#             logger.error(f"Error listing models: {e}. Please check your GEMINI_API_KEY and network connection.")
#         logger.info("--- End of model listing ---")


# host_agent/llm_provider.py

# # host_agent/llm_provider.py

# import os
# import json
# import logging
# import google.generativeai as genai
# from typing import Dict, Any, Optional, List

# from agent_registry import get_agent_url # Assurez-vous que ce module est correctement implémenté

# logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - [LLMProvider] %(message)s')
# logger = logging.getLogger(__name__)

# class LLMProvider:
#     def __init__(self, api_key: Optional[str] = None, model_name: str = "gemini-1.5-pro"):
#         self.api_key = api_key if api_key else os.getenv("GEMINI_API_KEY")
#         if not self.api_key:
#             logger.critical("GEMINI_API_KEY non trouvée. Veuillez la définir comme variable d'environnement ou la passer à LLMProvider.")
#             raise ValueError("GEMINI_API_KEY non trouvée. Veuillez la définir.")

#         genai.configure(api_key=self.api_key)

#         try:
#             # ⚠️ Utilise un nom de modèle valide pour le SDK (ex: "gemini-1.5-pro" / "gemini-1.5-flash").
#             # Comme discuté précédemment, "models/gemini-pro-latest" est une bonne option si
#             # les modèles 1.5-pro/flash ne sont pas directement disponibles pour votre clé/région.
#             self.model = genai.GenerativeModel(model_name)
#             self._chat_sessions: Dict[str, genai.ChatSession] = {}
#             logger.info(f"LLMProvider initialisé avec succès pour le modèle: {model_name}")

#         except Exception as e:
#             logger.critical(f"ERREUR FATALE: Échec de l'initialisation du modèle GenerativeModel '{model_name}'. Raison: {e}", exc_info=True)
#             logger.critical("Vérifie le nom du modèle, ta GEMINI_API_KEY et la région.")
#             raise ValueError(f"Échec de l'initialisation du LLM avec le modèle '{model_name}'. Vérifie les logs.")

#     def _get_chat_session(self, session_id: str) -> genai.ChatSession:
#         if session_id not in self._chat_sessions:
#             self._chat_sessions[session_id] = self.model.start_chat(history=[])
#             logger.info(f"Nouvelle session de chat créée pour l'ID: {session_id}")
#         return self._chat_sessions[session_id]

#     async def determine_action_plan(self, user_prompt: str, session_id: str) -> Dict[str, Any]:
#         """
#         Demande au LLM un plan d'actions (liste d'agents à appeler).
#         Réponse attendue: tableau JSON d'actions ou { "response": "..." }.
#         """
#         chat_session = self._get_chat_session(session_id)

#         A2A_CODEGEN_AGENT_URL = get_agent_url("a2a_codegen_agent")
#         GIT_AGENT_URL = get_agent_url("git_agent")
#         UML_AGENT_URL = get_agent_url("uml_agent")
#         CI_CD_AGENT_URL = get_agent_url("ci_cd_agent")

#         orchestration_prompt_template = f"""
# You are an AI orchestrator. Your task is to analyze the user's request and determine
# a sequence of actions, specifically identifying which specialized agents need to be called
# and what parameters to pass to them.

# **Règles de Décision des Agents :**
# 1.  **Génération de Code (Par Défaut) :** Si la demande de l'utilisateur implique la création, la génération ou la modification de code, votre première action par défaut DOIT être d'appeler le `a2a_codegen_agent`.
# 2.  **Versionnement Git (SUR DEMANDE EXPLICITE) :** N'appelez le `git_agent` **QUE si la requête mentionne explicitement Git** (ex: "crée un dépôt", "mets sur GitHub"). Toute action Git suit la génération de code.
# 3.  **Autres Agents :** `uml_agent`, `ci_cd_agent` uniquement si clairement demandés/déduits.
# 4.  **Format de sortie :** renvoyer **uniquement** un JSON valide (tableau d'objets action ou un objet {{"response": "..."}}
#    si conversationnel).

# Available agents:
# - a2a_codegen_agent (URL: {A2A_CODEGEN_AGENT_URL}): Generates code, README, etc.
#   Parameters:
#     - type: 'fullstack_project', 'frontend_only', 'backend_only', 'api_spec_only', 'readme', 'ci_cd_workflow', 'tests', 'dockerfile', 'kubernetes_config'
#     - language: 'python', 'javascript', 'typescript', 'java', 'go', 'rust', 'csharp', 'php', 'ruby', etc.
#     - framework (optional): 'react', 'vue', 'angular', 'flask', 'django', 'express', 'spring', etc.
#     - description: detailed description of the code to generate
#     - api_spec (optional)
#     - project_name (optional)

# - git_agent (URL: {GIT_AGENT_URL})
#   Parameters:
#     - action: 'create_repo', 'commit_files', 'push_branch', 'get_repo_files'
#     - repo_name (for create_repo)
#     - repo_url (optional) : utiliser {{{{repo_details.url}}}} si 'create_repo' a été appelé
#     - files (optional): dictionnaire {{"filename": "content"}} ; ex: {{{{generated_portfolio.files}}}}
#     - commit_message (optional)
#     - private (optional, default true)
#     - branch (optional, default 'main')

# - uml_agent (URL: {UML_AGENT_URL})
#   Parameters:
#     - type: 'class', 'sequence', 'activity'
#     - description
#     - code (optional)

# - ci_cd_agent (URL: {CI_CD_AGENT_URL})
#   Parameters:
#     - action: 'create_workflow', 'trigger_build', 'get_workflow_status'
#     - repo_url
#     - workflow_name
#     - workflow_content (optional)
#     - trigger_event (optional)

# Your output MUST be a JSON array of action objects. Each action object must contain at least "agent" and "parameters".
# If an agent's output is needed later, reference it with a placeholder like {{{{prev_key.field}}}}.
# When you reference an output later, **include an "output_key" on the producing action**.

# **Exemple (codegen seulement) :**
# [
#   {{
#     "agent": "a2a_codegen_agent",
#     "parameters": {{
#       "type": "fullstack_project",
#       "language": "python",
#       "framework": "flask",
#       "description": "App de gestion de tâches avec frontend React et backend Flask, MongoDB.",
#       "project_name": "task-manager-app"
#     }},
#     "output_key": "generated_project"
#   }}
# ]

# **Exemple (codegen + git demandé) :**
# [
#   {{
#     "agent": "a2a_codegen_agent",
#     "parameters": {{
#       "type": "frontend_only",
#       "language": "javascript",
#       "framework": "react",
#       "description": "Portfolio étudiant React.",
#       "project_name": "react-student-portfolio"
#     }},
#     "output_key": "generated_portfolio"
#   }},
#   {{
#     "agent": "git_agent",
#     "parameters": {{
#       "action": "create_repo",
#       "repo_name": "react-student-portfolio",
#       "private": true
#     }},
#     "output_key": "repo_details"
#   }},
#   {{
#     "agent": "git_agent",
#     "parameters": {{
#       "action": "commit_files",
#       "repo_url": "{{{{repo_details.url}}}}",
#       # --- CORRECTION APPLIQUÉE ICI : Les guillemets sont essentiels pour un JSON valide ---
#       "files": "{{{{generated_portfolio.files}}}}", 
#       "commit_message": "Initial commit"
#     }},
#     "output_key": "commit_status"
#   }}
# ]

# If the user's request is a greeting or does not require agent interaction, respond with:
# {{"response": "Your conversational response here."}}

# Respond with the JSON only (no extra text).
# """

#         logger.info(f"Détermination du plan d'action pour la session {session_id} avec le prompt: {user_prompt}")

#         try:
#             # ❌ AVANT: orchestration_prompt_template.format(...) -> PROBLÈME D’ACCOLADES
#             # ✅ MAINTENANT: on envoie directement la f-string
#             response = await chat_session.send_message_async(
#                 orchestration_prompt_template + "\nUser's Request: " + user_prompt,
#                 generation_config=genai.types.GenerationConfig(temperature=0.0)
#             )

#             response_text = (response.text or "").strip()
#             logger.info(f"Réponse brute du LLM pour le plan d'action: {response_text}")

#             # Nettoyage sûr des fences ```json ... ```
#             if response_text.startswith("```json"):
#                 response_text = response_text[len("```json"):].strip()
#             if response_text.endswith("```"):
#                 response_text = response_text[: -len("```")].strip()

#             # Deux formes acceptées : objet { "response": ... } ou tableau [...]
#             if response_text.startswith('{') and '"response"' in response_text:
#                 return json.loads(response_text)

#             action_plan = json.loads(response_text)  # doit être un tableau
#             if not isinstance(action_plan, list):
#                 # normalise si le LLM renvoie un objet au lieu d'un tableau
#                 action_plan = [action_plan]
#             logger.info(f"Plan d'action déterminé pour {session_id}: {action_plan}")
#             return {"action_plan": action_plan}

#         except json.JSONDecodeError as e:
#             logger.error(
#                 f"Réponse LLM non-JSON pour la session {session_id}: {response_text}. Erreur: {e}",
#                 exc_info=True
#             )
#             return {"error": f"Échec parsing JSON: {e}", "raw_response": response_text}
#         except Exception as e:
#             logger.error(f"Erreur LLM (plan d'action) pour la session {session_id}: {e}", exc_info=True)
#             return {"error": f"Erreur LLM interne: {e}"}

#     async def synthesize_response(self, original_prompt: str, agent_results: Dict[str, Any], session_id: str) -> str:
#         """
#         Synthétise une réponse conviviale basée sur les résultats des agents.
#         """
#         chat_session = self._get_chat_session(session_id)

#         synthesis_instruction = """
# You are a helpful AI assistant. Summarize clearly what was done and the outcomes.
# Highlight any errors.

# Original User Request:
# {original_prompt}

# Agent Execution Results (JSON):
# {agent_results_json}
# """

#         results_json_str = json.dumps(agent_results, indent=2, ensure_ascii=False)
#         full_prompt = synthesis_instruction.format(
#             original_prompt=original_prompt,
#             agent_results_json=results_json_str
#         )

#         logger.info(f"Synthèse de la réponse finale pour la session {session_id}...")
#         try:
#             response = await chat_session.send_message_async(
#                 full_prompt,
#                 generation_config=genai.types.GenerationConfig(temperature=0.5)
#             )
#             return (response.text or "").strip()
#         except Exception as e:
#             logger.error(f"Erreur lors de la synthèse de la réponse pour la session {session_id}: {e}", exc_info=True)
#             return f"Une erreur est survenue lors de la synthèse de la réponse: {e}. Résultats bruts:\n{results_json_str}"

#     @staticmethod
#     def list_available_models_info(api_key: Optional[str] = None):
#         _api_key = api_key if _api_key else os.getenv("GEMINI_API_KEY")
#         if not _api_key:
#             logger.warning("GEMINI_API_KEY non définie. Impossible de lister les modèles.")
#             return

#         genai.configure(api_key=_api_key)
#         logger.info("\n--- Liste des modèles Gemini disponibles ---")
#         try:
#             found = False
#             for m in genai.list_models():
#                 if hasattr(m, 'supported_generation_methods') and \
#                    any(method in m.supported_generation_methods for method in ['generateContent', 'bidiGenerateContent']):
#                     logger.info(f"  Nom: {m.name}")
#                     logger.info(f"  Description: {getattr(m, 'description', '')}")
#                     logger.info(f"  Méthodes: {m.supported_generation_methods}")
#                     logger.info("-" * 30)
#                     if any(k in m.name.lower() for k in ['gemini-pro', 'gemini-1.5', 'gemini-flash']):
#                         found = True
#             if not found:
#                 logger.warning("Aucun modèle 'gemini-*' compatible trouvé. Vérifie l'accès/région.")
#         except Exception as e:
#             logger.error(f"Erreur lors de la liste des modèles: {e}.", exc_info=True)
#         logger.info("--- Fin de la liste ---")




# import os
# import json
# import logging
# import google.generativeai as genai
# from typing import Dict, Any, Optional, List, Union

# from agent_registry import get_agent_url # Assurez-vous que ce module est correctement implémenté

# logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - [LLMProvider] %(message)s')
# logger = logging.getLogger(__name__)

# class LLMProvider:
#     def __init__(self, api_key: Optional[str] = None, model_name: str = "gemini-1.5-pro"):
#         self.api_key = api_key if api_key else os.getenv("GEMINI_API_KEY")
#         if not self.api_key:
#             logger.critical("GEMINI_API_KEY non trouvée. Veuillez la définir comme variable d'environnement ou la passer à LLMProvider.")
#             raise ValueError("GEMINI_API_KEY non trouvée. Veuillez la définir.")

#         genai.configure(api_key=self.api_key)

#         try:
#             # ⚠️ Utilise un nom de modèle valide pour le SDK (ex: "gemini-1.5-pro" / "gemini-1.5-flash").
#             # model_name = "gemini-1.5-flash" # Vous pouvez tester avec un modèle plus rapide si disponible
#             self.model = genai.GenerativeModel(model_name)
#             self._chat_sessions: Dict[str, genai.ChatSession] = {}
#             logger.info(f"LLMProvider initialisé avec succès pour le modèle: {model_name}")

#         except Exception as e:
#             logger.critical(f"ERREUR FATALE: Échec de l'initialisation du modèle GenerativeModel '{model_name}'. Raison: {e}", exc_info=True)
#             logger.critical("Vérifie le nom du modèle, ta GEMINI_API_KEY et la région.")
#             raise ValueError(f"Échec de l'initialisation du LLM avec le modèle '{model_name}'. Vérifie les logs.")

#     def _get_chat_session(self, session_id: str) -> genai.ChatSession:
#         if session_id not in self._chat_sessions:
#             self._chat_sessions[session_id] = self.model.start_chat(history=[])
#             logger.info(f"Nouvelle session de chat créée pour l'ID: {session_id}")
#         return self._chat_sessions[session_id]

#     async def determine_action_plan(
#         self,
#         user_prompt: str,
#         session_id: str,
#         project_context: Optional[Dict[str, Any]] = None
#     ) -> Dict[str, Any]:
#         """
#         Demande au LLM un plan d'actions (liste d'agents à appeler).
#         Réponse attendue: tableau JSON d'actions ou { "response": "..." }.
#         """
#         chat_session = self._get_chat_session(session_id)

#         A2A_CODEGEN_AGENT_URL = get_agent_url("a2a_codegen_agent")
#         GIT_AGENT_URL = get_agent_url("git_agent") # C'est l'URL du Git Client Bridge
#         UML_AGENT_URL = get_agent_url("uml_agent")
#         CI_CD_AGENT_URL = get_agent_url("ci_cd_agent")

#         project_context_str = ""
#         project_file_count = 0 # Pour le récapitulatif conversationnel
#         if project_context and project_context.get("files"):
#             project_file_count = len(project_context["files"])
#             file_summaries = []
#             # Pour l'analyse générale, nous pourrions résumer les types de fichiers et les répertoires
#             file_extensions = {}
#             top_directories = set()
#             for file_data in project_context["files"]:
#                 file_path = file_data.get("path", "unknown_path")
                
#                 # Collecter les extensions
#                 ext = os.path.splitext(file_path)[1].lower()
#                 if ext:
#                     file_extensions[ext] = file_extensions.get(ext, 0) + 1
                
#                 # Collecter les répertoires de niveau supérieur
#                 if '/' in file_path:
#                     top_directories.add(file_path.split('/')[0])
                
#                 # Tronquer le contenu pour le prompt principal du LLM
#                 content_preview = file_data.get("content", "")
#                 if len(content_preview) > 500:
#                     content_preview = content_preview[:490] + "...\n(contenu tronqué)"
                
#                 file_summaries.append(f"- `{file_path}`:\n```\n{content_preview}\n```")

#             # Créer un résumé plus riche pour le LLM
#             ext_summary = ', '.join([f"{count} {ext}" for ext, count in sorted(file_extensions.items(), key=lambda item: item[1], reverse=True)[:3]])
#             dir_summary = ', '.join(sorted(list(top_directories))[:3])

#             project_context_str = f"""
# --- CONTEXTE DU PROJET OUVERT ---
# Le répertoire racine du projet actuel est : `{project_context.get('projectRoot', 'N/A')}`.
# Votre espace de travail contient {project_file_count} fichiers.
# Types de fichiers les plus courants: {ext_summary if ext_summary else 'aucun type de fichier détecté'}.
# Dossiers principaux: {dir_summary if dir_summary else 'aucun répertoire principal détecté'}.
# Voici une liste des fichiers et de leur contenu (tronqué si long) :
# {'\n'.join(file_summaries)}
# --- FIN CONTEXTE DU PROJET ---
# """
#         # --- FIN DE LA MODIFICATION DU PROMPT ---

#         orchestration_prompt_template = f"""
# You are an AI orchestrator. Your task is to analyze the user's request and determine
# a sequence of actions, specifically identifying which specialized agents need to be called
# and what parameters to pass to them. If no agent action is necessary, provide a direct conversational response.

# **Règles de Décision des Agents :**

# 1.  **Analyse de Projet Générale (Priorité Conversationnelle) :**
#     *   Si la demande de l'utilisateur est une demande générale d'analyse ou de description du projet (ex: "Analyse mon projet", "Décris ce projet", "Que contient mon projet ?"),
#         *   NE PAS appeler d'agent.
#         *   Si le `project_context` EST disponible et contient des fichiers (il y a plus de 0 fichiers), générez une réponse conversationnelle au format `{{ "response": "..." }}` qui résume la structure et le contenu des fichiers du projet en utilisant les informations fournies dans le `CONTEXTE DU PROJET OUVERT`.
#             *   Exemple de réponse: "Votre projet semble être un projet [type de projet/langue principale] avec {project_file_count} fichiers. Il contient principalement [extensions/types de fichiers courants]. Les dossiers importants incluent [liste de dossiers]."
#         *   Si le `project_context` N'EST PAS disponible ou est vide (0 fichiers), informez l'utilisateur que le contexte n'est pas accessible.
#             *   Réponse: `{{ "response": "Je n'ai pas de contexte de projet à analyser. Veuillez vous assurer qu'un dossier de travail est ouvert dans VS Code et que le contexte a été envoyé." }}`

# 2.  **Versionnement Git (SUR DEMANDE EXPLICITE UNIQUEMENT) :**
#     *   N'appelez le `git_agent` **QUE si la requête mentionne explicitement Git** (ex: "crée un dépôt Git", "mets sur GitHub", "commit les changements", "quel est le statut Git", "initialise Git", "push ma branche").
#     *   Si le `git_agent` est appelé, assurez-vous que `current_working_directory` est toujours résolu via le placeholder `{{project_context.projectRoot}}` si le contexte est disponible.

# 3.  **Génération de Code / Modification (Par Défaut si la demande est spécifique au code) :**
#     *   Si la demande de l'utilisateur implique la création, la génération ou la modification de code, votre première action par défaut DOIT être d'appeler le `a2a_codegen_agent`.

# 4.  **Autres Agents :** `uml_agent`, `ci_cd_agent` uniquement si clairement demandés/déduits.

# 5.  **Format de sortie :** renvoyer **uniquement** un JSON valide (tableau d'objets action ou un objet {{"response": "..."}} si conversationnel).

# Available agents:
# - a2a_codegen_agent (URL: {A2A_CODEGEN_AGENT_URL}): Generates code, README, etc.
#   Parameters:
#     - type: 'fullstack_project', 'frontend_only', 'backend_only', 'api_spec_only', 'readme', 'ci_cd_workflow', 'tests', 'dockerfile', 'kubernetes_config', 'modify_file', 'add_file'
#     - language: 'python', 'javascript', 'typescript', 'java', 'go', 'rust', 'csharp', 'php', 'ruby', etc.
#     - framework (optional): 'react', 'vue', 'angular', 'flask', 'django', 'express', 'spring', etc.
#     - description: detailed description of the code to generate or the modification to perform
#     - api_spec (optional)
#     - project_name (optional)
#     - file_path (required for 'modify_file'/'add_file'): The relative path of the file to modify or add.
#     - current_content (required for 'modify_file'): The current content of the file. Use '{{{{project_context.files[i].content}}}}' with the correct index.
#     - context (optional): Can be used to provide existing project files for modification/addition if 'current_content' is not specific enough.
#                          Use '{{{{project_context.files}}}}' if the user provides project context and the LLM needs a broader view.

# - git_agent (URL: {GIT_AGENT_URL})
#   Parameters:
#     - action: 'create_repo', 'commit_files', 'push_branch', 'get_repo_status', 'get_repo_files', 'init_repo'
#     - repo_name (for create_repo)
#     - repo_url (optional) : utiliser {{{{repo_details.url}}}} si 'create_repo' a été appelé
#     - files (optional): dictionnaire {{"filename": "content"}} ; ex: {{{{generated_portfolio.files}}}} (pour des fichiers générés par codegen)
#     - project_files (optional): La liste des fichiers du projet ouvert (format: [{{"path": "relative/path", "content": "file content"}}]).
#                                 Utilisez '{{{{project_context.files}}}}' pour passer les fichiers de l'espace de travail.
#     - commit_message (optional)
#     - private (optional, default true)
#     - branch (optional, default 'main')
#     - commit_all (optional, default false): si vrai, 'git add .' est exécuté avant le commit.
#     - current_working_directory (optional): Chemin absolu du répertoire où exécuter les commandes Git.
#                                             Utilisez '{{{{project_context.projectRoot}}}}' pour le répertoire racine de VS Code.

# - uml_agent (URL: {UML_AGENT_URL})
#   Parameters:
#     - type: 'class', 'sequence', 'activity'
#     - description
#     - code (optional)

# - ci_cd_agent (URL: {CI_CD_AGENT_URL})
#   Parameters:
#     - action: 'create_workflow', 'trigger_build', 'get_workflow_status'
#     - repo_url
#     - workflow_name
#     - workflow_content (optional)
#     - trigger_event (optional)

# Your output MUST be a JSON array of action objects. Each action object must contain at least "agent" and "parameters".
# If an agent's output is needed later, reference it with a placeholder like {{{{prev_key.field}}}}.
# When you reference an output later, **include an "output_key" on the producing action**.

# **Exemple (analyse de projet conversationnelle) :**
# Si l'utilisateur dit: "Analyse mon projet" et que le contexte est disponible.
# {{"response": "Votre projet semble être un projet Python avec {project_file_count} fichiers. Il contient principalement des scripts (.py) et un fichier de configuration. Les dossiers importants incluent 'src' et 'tests'."}}

# **Exemple (codegen seulement) :**
# [
#   {{
#     "agent": "a2a_codegen_agent",
#     "parameters": {{
#       "type": "fullstack_project",
#       "language": "python",
#       "framework": "flask",
#       "description": "App de gestion de tâches avec frontend React et backend Flask, MongoDB.",
#       "project_name": "task-manager-app"
#     }},
#     "output_key": "generated_project"
#   }}
# ]

# **Exemple (codegen + git demandé) :**
# [
#   {{
#     "agent": "a2a_codegen_agent",
#     "parameters": {{
#       "type": "frontend_only",
#       "language": "javascript",
#       "framework": "react",
#       "description": "Portfolio étudiant React.",
#       "project_name": "react-student-portfolio"
#     }},
#     "output_key": "generated_portfolio"
#   }},
#   {{
#     "agent": "git_agent",
#     "parameters": {{
#       "action": "create_repo",
#       "repo_name": "react-student-portfolio",
#       "private": true
#     }},
#     "output_key": "repo_details"
#   }},
#   {{
#     "agent": "git_agent",
#     "parameters": {{
#       "action": "commit_files",
#       "repo_url": "{{{{repo_details.url}}}}",
#       "files": "{{{{generated_portfolio.files}}}}",
#       "commit_message": "Initial commit"
#     }},
#     "output_key": "commit_status"
#   }}
# ]

# **Exemple (modification d'un fichier existant) :**
# Si l'utilisateur dit: "Modifie le fichier 'src/main.py' pour ajouter une nouvelle route /hello."
# [
#   {{
#     "agent": "a2a_codegen_agent",
#     "parameters": {{
#       "type": "modify_file",
#       "language": "python",
#       "file_path": "src/main.py",
#       "current_content": "{{{{project_context.files[0].content}}}}", // Assurez-vous d'utiliser le bon index ou logique de recherche
#       "description": "Ajouter une route '/hello' qui retourne 'Hello from modified app!'"
#     }},
#     "output_key": "modified_file_output"
#   }}
# ]


# **Exemple (Git Agent utilisant le contexte du projet pour init et commit) :**
# Si l'utilisateur dit: "Initialise un dépôt Git dans ce projet et fais un premier commit avec tous les fichiers actuels."
# [
#   {{
#     "agent": "git_agent",
#     "parameters": {{
#       "action": "init_repo",
#       "current_working_directory": "{{{{project_context.projectRoot}}}}"
#     }},
#     "output_key": "init_status"
#   }},
#   {{
#     "agent": "git_agent",
#     "parameters": {{
#       "action": "commit_files",
#       "current_working_directory": "{{{{project_context.projectRoot}}}}",
#       "project_files": "{{{{project_context.files}}}}",
#       "commit_all": true,
#       "commit_message": "Initial commit from AI with existing project files"
#     }},
#     "output_key": "commit_status"
#   }}
# ]

# If the user's request is a greeting or does not require agent interaction, respond with:
# {{"response": "Your conversational response here."}}

# Respond with the JSON only (no extra text).
# """

#         logger.info(f"Détermination du plan d'action pour la session {session_id} avec le prompt: {user_prompt}")
#         if project_context_str:
#             logger.info(f"Contexte du projet inclus: {project_context_str[:500]}...")

#         try:
#             full_llm_prompt = orchestration_prompt_template
            
#             # Détection de la demande d'analyse générale AVANT d'ajouter le contexte au prompt
#             is_general_project_analysis_request = any(
#                 phrase in user_prompt.lower() for phrase in ["analyse mon projet", "décris ce projet", "que contient mon projet", "résume mon projet"]
#             )

#             # Si c'est une demande d'analyse générale, nous pouvons pré-filtrer la réponse si le contexte est absent
#             if is_general_project_analysis_request and (not project_context or not project_context.get("files")):
#                 return {"response": "Je n'ai pas de contexte de projet à analyser. Veuillez vous assurer qu'un dossier de travail est ouvert dans VS Code et que le contexte a été envoyé."}
            
#             # Ajoutez le contexte du projet AU PROMPT pour que le LLM puisse l'utiliser pour la réponse conversationnelle ou l'action d'agent
#             if project_context_str:
#                 full_llm_prompt += project_context_str
#             full_llm_prompt += "\nUser's Request: " + user_prompt

#             response = await chat_session.send_message_async(
#                 full_llm_prompt,
#                 generation_config=genai.types.GenerationConfig(temperature=0.0) # Gardez un température basse pour des réponses prévisibles
#             )

#             response_text = (response.text or "").strip()
#             logger.info(f"Réponse brute du LLM pour le plan d'action: {response_text}")

#             # Nettoyage sûr des fences ```json ... ```
#             if response_text.startswith("```json"):
#                 response_text = response_text[len("```json"):].strip()
#             if response_text.endswith("```"):
#                 response_text = response_text[: -len("```")].strip()

#             # Deux formes acceptées : objet { "response": ... } ou tableau [...]
#             if response_text.startswith('{') and '"response"' in response_text:
#                 return json.loads(response_text)

#             action_plan = json.loads(response_text)  # doit être un tableau
#             if not isinstance(action_plan, list):
#                 # normalise si le LLM renvoie un objet au lieu d'un tableau
#                 action_plan = [action_plan]
#             logger.info(f"Plan d'action déterminé pour {session_id}: {action_plan}")
#             return {"action_plan": action_plan}

#         except json.JSONDecodeError as e:
#             logger.error(
#                 f"Réponse LLM non-JSON pour la session {session_id}: {response_text}. Erreur: {e}",
#                 exc_info=True
#             )
#             return {"error": f"Échec parsing JSON: {e}", "raw_response": response_text}
#         except Exception as e:
#             logger.error(f"Erreur LLM (plan d'action) pour la session {session_id}: {e}", exc_info=True)
#             return {"error": f"Erreur LLM interne: {e}"}

#     async def synthesize_response(self, original_prompt: str, agent_results: Dict[str, Any], session_id: str) -> str:
#         """
#         Synthétise une réponse conviviale basée sur les résultats des agents.
#         """
#         chat_session = self._get_chat_session(session_id)

#         synthesis_instruction = """
# You are a helpful AI assistant. Summarize clearly what was done and the outcomes.
# Highlight any errors.

# Original User Request:
# {original_prompt}

# Agent Execution Results (JSON):
# {agent_results_json}
# """

#         results_json_str = json.dumps(agent_results, indent=2, ensure_ascii=False)
#         full_prompt = synthesis_instruction.format(
#             original_prompt=original_prompt,
#             agent_results_json=results_json_str
#         )

#         logger.info(f"Synthèse de la réponse finale pour la session {session_id}...")
#         try:
#             response = await chat_session.send_message_async(
#                 full_prompt,
#                 generation_config=genai.types.GenerationConfig(temperature=0.5)
#             )
#             return (response.text or "").strip()
#         except Exception as e:
#             logger.error(f"Erreur lors de la synthèse de la réponse pour la session {session_id}: {e}", exc_info=True)
#             return f"Une erreur est survenue lors de la synthèse de la réponse: {e}. Résultats bruts:\n{results_json_str}"

#     @staticmethod
#     def list_available_models_info(api_key: Optional[str] = None):
#         _api_key = api_key if _api_key else os.getenv("GEMINI_API_KEY")
#         if not _api_key:
#             logger.warning("GEMINI_API_KEY non définie. Impossible de lister les modèles.")
#             return

#         genai.configure(api_key=_api_key)
#         logger.info("\n--- Liste des modèles Gemini disponibles ---")
#         try:
#             found = False
#             for m in genai.list_models():
#                 if hasattr(m, 'supported_generation_methods') and \
#                    any(method in m.supported_generation_methods for method in ['generateContent', 'bidiGenerateContent']):
#                     logger.info(f"  Nom: {m.name}")
#                     logger.info(f"  Description: {getattr(m, 'description', '')}")
#                     logger.info(f"  Méthodes: {m.supported_generation_methods}")
#                     logger.info("-" * 30)
#                     if any(k in m.name.lower() for k in ['gemini-pro', 'gemini-1.5', 'gemini-flash']):
#                         found = True
#             if not found:
#                 logger.warning("Aucun modèle 'gemini-*' compatible trouvé. Vérifie l'accès/région.")
#         except Exception as e:
#             logger.error(f"Erreur lors de la liste des modèles: {e}.", exc_info=True)
#         logger.info("--- Fin de la liste ---")

import os
import json
import logging
import google.generativeai as genai
from typing import Dict, Any, Optional, List, Union
import re 
import httpx 

from openai import AsyncOpenAI 
from openai import APIError, APIConnectionError, RateLimitError

# Assurez-vous que agent_registry.py est accessible ou commentez si non nécessaire pour cette seule classe
# from agent_registry import get_agent_url 

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - [LLMProvider] %(message)s')
logger = logging.getLogger(__name__)

class LLMProvider:
    def __init__(self, api_key: Optional[str] = None, openrouter_api_key: Optional[str] = None, 
                 model_name: str = "gemini-pro", # Maintenu comme nom préféré ou par défaut
                 openrouter_model_name: str = "qwen/qwen-2.5-coder-32b-instruct",
                 edenai_api_key: Optional[str] = None, edenai_model_name: str = "groq/llama3-70b-8192"):
        
        # Configuration Gemini (Principal)
        self.gemini_api_key = api_key if api_key else os.getenv("GEMINI_API_KEY")
        self.gemini_model = None
        self.actual_gemini_model_name = None # Pour stocker le nom du modèle réellement utilisé

        if not self.gemini_api_key:
            logger.warning("GEMINI_API_KEY non trouvée. Gemini ne sera pas disponible.")
        else:
            try:
                genai.configure(api_key=self.gemini_api_key)
                
                # --- DÉBUT DE LA CORRECTION : Sélection automatique du modèle Gemini ---
                available_gemini_models = []
                try:
                    for m in genai.list_models():
                        if hasattr(m, 'supported_generation_methods') and \
                           any(method in m.supported_generation_methods for method in ['generateContent', 'bidiGenerateContent']):
                            available_gemini_models.append(m.name)
                except Exception as e:
                    logger.critical(f"ERREUR: Échec de la liste des modèles Gemini disponibles. Raison: {e}", exc_info=True)
                    logger.critical("Vérifie ta GEMINI_API_KEY et ta connexion réseau.")

                if available_gemini_models:
                    # Tenter d'abord le modèle spécifié par l'utilisateur si disponible
                    if model_name in available_gemini_models:
                        self.actual_gemini_model_name = model_name
                        logger.info(f"Modèle Gemini préféré '{model_name}' trouvé et sera utilisé.")
                    else:
                        # Sinon, prendre le premier modèle "gemini-pro" ou "gemini-1.0-pro" disponible
                        found_pro = False
                        for m_name in available_gemini_models:
                            if "gemini-pro" in m_name.lower():
                                self.actual_gemini_model_name = m_name
                                found_pro = True
                                logger.info(f"Modèle Gemini par défaut '{m_name}' (pro) trouvé et sera utilisé.")
                                break
                        if not found_pro and available_gemini_models:
                            self.actual_gemini_model_name = available_gemini_models[0]
                            logger.info(f"Aucun modèle 'gemini-pro' trouvé. Le premier modèle disponible '{self.actual_gemini_model_name}' sera utilisé.")
                
                if self.actual_gemini_model_name:
                    self.gemini_model = genai.GenerativeModel(self.actual_gemini_model_name)
                    logger.info(f"LLMProvider initialisé avec succès pour le modèle Gemini: {self.actual_gemini_model_name} (Principal)")
                else:
                    logger.critical("ERREUR: Aucun modèle Gemini compatible trouvé ou initialisation du client Gemini échouée. Gemini ne sera pas disponible.")
                    self.gemini_model = None # S'assurer que le modèle est None si non initialisé
                # --- FIN DE LA CORRECTION : Sélection automatique du modèle Gemini ---
            
            except Exception as e:
                logger.critical(f"ERREUR: Échec de l'initialisation finale du modèle Gemini. Raison: {e}", exc_info=True)
                logger.critical("Vérifie le nom du modèle Gemini, ta GEMINI_API_KEY et la région.")
            
        self._chat_sessions: Dict[str, genai.ChatSession] = {} # Pour les sessions Gemini
        self.openrouter_model_name = openrouter_model_name

        # Configuration OpenRouter (Fallback 1)
        self.openrouter_api_key = openrouter_api_key if openrouter_api_key else os.getenv("OPENROUTER_API_KEY")
        self.openrouter_client = None
        if not self.openrouter_api_key:
            logger.warning("OPENROUTER_API_KEY non trouvée. OpenRouter ne sera pas disponible.")
        else:
            try:
                self.openrouter_client = AsyncOpenAI( 
                    base_url="https://openrouter.ai/api/v1",
                    api_key=self.openrouter_api_key,
                )
                logger.info(f"LLMProvider initialisé avec succès pour OpenRouter avec le modèle: {openrouter_model_name} (Fallback 1)")
            except Exception as e:
                logger.critical(f"ERREUR: Échec de l'initialisation du client OpenRouter. Raison: {e}", exc_info=True)

        # Configuration EdenAI (Fallback 2)
        self.edenai_api_key = edenai_api_key if edenai_api_key else os.getenv("EDENAI_API_KEY")
        self.edenai_model_name = edenai_model_name
        self.edenai_base_url = "https://api.edenai.run/v2/llm/chat"
        self.edenai_http_client = None 
        if not self.edenai_api_key:
            logger.warning("EDENAI_API_KEY non trouvée. EdenAI ne sera pas disponible.")
        else:
            try:
                logger.info(f"LLMProvider initialisé pour EdenAI avec le modèle: {edenai_model_name} (Fallback 2)")
            except Exception as e:
                logger.critical(f"ERREUR: Échec de l'initialisation de la configuration EdenAI. Raison: {e}", exc_info=True)


        # Vérification finale : au moins un fournisseur doit être initialisé
        if not self.gemini_model and not self.openrouter_client and not self.edenai_api_key:
            raise ValueError("Aucun fournisseur LLM (Gemini, OpenRouter ou EdenAI) n'a pu être initialisé correctement. Veuillez vérifier vos clés d'API, les noms de modèle et les crédits pour EdenAI.")


    def _get_chat_session(self, session_id: str) -> genai.ChatSession:
        if self.gemini_model:
            if session_id not in self._chat_sessions:
                # Utiliser le nom du modèle réellement choisi pour démarrer la session
                self._chat_sessions[session_id] = self.gemini_model.start_chat(history=[])
                logger.info(f"Nouvelle session de chat Gemini créée pour l'ID: {session_id} avec le modèle {self.actual_gemini_model_name}")
            return self._chat_sessions[session_id]
        else:
            raise RuntimeError("La session de chat Gemini n'est pas disponible car le modèle Gemini n'a pas été initialisé.")

    # Fichier: llm_provider.py

# Remplacez la fonction _resolve_placeholders existante par celle-ci :
    def _resolve_placeholders(self, data: Any, context: Dict[str, Any], agent_results: Dict[str, Any]) -> Any:
        """
        Résout les placeholders de la forme '{{key.field}}' dans un dictionnaire ou une liste.
        Cherche d'abord dans `agent_results`, puis dans `context`.
        Si l'entrée `data` est exclusivement un placeholder, renvoie l'objet Python résolu (list, dict, str, etc.).
        Si le placeholder est une partie d'une chaîne plus grande, renvoie toujours une représentation stringifiée.
        """
        # Regex pour correspondre à un placeholder complet de type {{key.field}} ou {{key[idx].field}}
        full_placeholder_pattern = r"\{\{(\w+)(?:\.(\w+)(?:\[(\d+)\])?(?:\.(\w+))*)*\}\}"

        # 1. Traitement du cas où `data` est une chaîne qui est *exclusivement* un placeholder
        if isinstance(data, str) and re.fullmatch(full_placeholder_pattern, data):
            path_str = data[2:-2]  # Supprimer {{ et }}
            
            parts = []
            temp_part = ""
            i = 0
            while i < len(path_str):
                if path_str[i] == '[':
                    if temp_part:
                        parts.append(temp_part)
                        temp_part = ""
                    j = path_str.find(']', i)
                    if j != -1:
                        parts.append(path_str[i+1:j])
                        i = j + 1
                        if i < len(path_str) and path_str[i] == '.':
                            i += 1
                        continue
                elif path_str[i] == '.':
                    if temp_part:
                        parts.append(temp_part)
                        temp_part = ""
                else:
                    temp_part += path_str[i]
                i += 1
            if temp_part:
                parts.append(temp_part)

            if not parts:
                logger.warning(f"[Placeholder] Placeholder mal formé ou vide (direct): {data}. Laissant tel quel.")
                return data

            root_key = parts[0]
            current_value = None

            if root_key in agent_results:
                current_value = agent_results.get(root_key)
            elif root_key in context:
                current_value = context.get(root_key)
            
            if current_value is not None:
                # Traverser le chemin
                for part in parts[1:]:
                    if current_value is None:
                        break
                    if isinstance(part, str) and part.isdigit(): # C'est un index de liste
                        index = int(part)
                        if isinstance(current_value, list) and len(current_value) > index:
                            current_value = current_value[index]
                        else:
                            current_value = None
                            break
                    else: # C'est une clé de dictionnaire
                        if isinstance(current_value, dict):
                            current_value = current_value.get(part)
                        else:
                            current_value = None
                            break
                
                if current_value is not None:
                    return current_value # Retourne l'objet Python résolu directement

            logger.warning(f"[Placeholder] Impossible de résoudre complètement le placeholder (direct): {data}. Laissant tel quel.")
            return data

        # 2. Traitement récursif pour les dictionnaires et les listes (pas de modification majeure)
        if isinstance(data, dict):
            return {k: self._resolve_placeholders(v, context, agent_results) for k, v in data.items()}
        elif isinstance(data, list):
            return [self._resolve_placeholders(elem, context, agent_results) for elem in data]
        
        # 3. Traitement du cas où `data` est une chaîne contenant des placeholders et/ou d'autres textes
        elif isinstance(data, str):
            # Utilisez re.sub pour remplacer les placeholders intégrés
            pattern = r"\{\{(\w+)(?:\.(\w+)(?:\[(\d+)\])?(?:\.(\w+))*)*\}\}" # Le même pattern que full_placeholder_pattern
            
            def replace_match_for_string_embedding(match):
                full_placeholder = match.group(0)
                path_inner = full_placeholder[2:-2]

                parts = []
                temp_part = ""
                i = 0
                while i < len(path_inner):
                    if path_inner[i] == '[':
                        if temp_part:
                            parts.append(temp_part)
                            temp_part = ""
                        j = path_inner.find(']', i)
                        if j != -1:
                            parts.append(path_inner[i+1:j])
                            i = j + 1
                            if i < len(path_inner) and path_inner[i] == '.':
                                i += 1
                            continue
                    elif path_inner[i] == '.':
                        if temp_part:
                            parts.append(temp_part)
                            temp_part = ""
                    else:
                        temp_part += path_inner[i]
                    i += 1
                if temp_part:
                    parts.append(temp_part)


                if not parts:
                    return full_placeholder # Placeholder mal formé

                root_key = parts[0]
                current_value = None

                if root_key in agent_results:
                    current_value = agent_results.get(root_key)
                elif root_key in context:
                    current_value = context.get(root_key)

                if current_value is None:
                    return full_placeholder # Clé racine non trouvée

                # Traverser le chemin
                for part in parts[1:]:
                    if current_value is None:
                        break
                    if isinstance(part, str) and part.isdigit(): # C'est un index de liste
                        index = int(part)
                        if isinstance(current_value, list) and len(current_value) > index:
                            current_value = current_value[index]
                        else:
                            current_value = None
                            break
                    else: # C'est une clé de dictionnaire
                        if isinstance(current_value, dict):
                            current_value = current_value.get(part)
                        else:
                            current_value = None
                            break
                
                if current_value is not None:
                    if isinstance(current_value, (dict, list)):
                        return json.dumps(current_value) # Stringifie pour l'intégration dans une chaîne
                    return str(current_value)
                
                return full_placeholder # Impossible de résoudre complètement
            
            return re.sub(pattern, replace_match_for_string_embedding, data)
        return data

    async def determine_action_plan(
        self,
        user_prompt: str,
        session_id: str,
        project_context: Optional[Dict[str, Any]] = None,
        # Pour le suivi des résultats des agents déjà exécutés dans cette "session" d'orchestration
        # Utile si determine_action_plan est appelé plusieurs fois pour une séquence d'actions.
        current_agent_results: Optional[Dict[str, Any]] = None 
    ) -> Dict[str, Any]:
        """
        Demande au LLM un plan d'actions (liste d'agents à appeler).
        Réponse attendue: tableau JSON d'actions ou { "response": "..." }.
        Tente Gemini en premier, puis bascule sur OpenRouter, puis EdenAI.
        """
        if current_agent_results is None:
            current_agent_results = {}

        # Assurez-vous que get_agent_url est défini ou fournissez des URLs par défaut si agent_registry n'est pas utilisé
        try:
            from agent_registry import get_agent_url
            A2A_CODEGEN_AGENT_URL = get_agent_url("a2a_codegen_agent")
            GIT_AGENT_URL = get_agent_url("git_agent") 
            UML_AGENT_URL = get_agent_url("uml_agent")
            CI_CD_AGENT_URL = get_agent_url("ci_cd_agent")
        except ImportError:
            logger.warning("Impossible d'importer agent_registry.get_agent_url. Utilisation d'URL d'agent par défaut.")
            A2A_CODEGEN_AGENT_URL = os.getenv("A2A_CODEGEN_AGENT_URL", "http://localhost:8006/send_codegen_request")
            GIT_AGENT_URL = os.getenv("A2A_GIT_CLIENT_BRIDGE_URL", "http://localhost:8007/send_git_command")
            UML_AGENT_URL = os.getenv("A2A_UML_AGENT_URL", "http://localhost:8009/generate_uml")
            CI_CD_AGENT_URL = os.getenv("A2A_CI_CD_AGENT_URL", "http://localhost:8010/ci_cd_action")


        project_context_str = ""
        project_file_count = 0 
        if project_context and project_context.get("files"):
            project_file_count = len(project_context["files"])
            file_summaries = []
            
            file_extensions = {}
            top_directories = set()
            for file_data in project_context["files"]:
                file_path = file_data.get("path", "unknown_path")
                
                ext = os.path.splitext(file_path)[1].lower()
                if ext:
                    file_extensions[ext] = file_extensions.get(ext, 0) + 1
                
                if '/' in file_path:
                    top_directories.add(file_path.split('/')[0])
                
                content_preview = file_data.get("content", "")
                if len(content_preview) > 500:
                    content_preview = content_preview[:490] + "...\n(contenu tronqué)"
                
                file_summaries.append(f"- `{file_path}`:\n```\n{content_preview}\n```")

            ext_summary = ', '.join([f"{count} {ext}" for ext, count in sorted(file_extensions.items(), key=lambda item: item[1], reverse=True)[:3]])
            dir_summary = ', '.join(sorted(list(top_directories))[:3])

            project_context_str = f"""
--- CONTEXTE DU PROJET OUVERT ---
Le répertoire racine du projet actuel est : `{project_context.get('projectRoot', 'N/A')}`.
Votre espace de travail contient {project_file_count} fichiers.
Types de fichiers les plus courants: {ext_summary if ext_summary else 'aucun type de fichier détecté'}.
Dossiers principaux: {dir_summary if dir_summary else 'aucun répertoire principal détecté'}.
Voici une liste des fichiers et de leur contenu (tronqué si long) :
{'\n'.join(file_summaries)}
--- FIN CONTEXTE DU PROJET ---
"""
        # Ajouter les résultats des agents précédents au contexte pour que le LLM puisse y faire référence
        if current_agent_results:
            results_str = json.dumps(current_agent_results, indent=2, ensure_ascii=False)
            project_context_str += f"""
--- RÉSULTATS DES ACTIONS PRÉCÉDENTES ---
Voici les résultats des actions d'agents qui ont déjà été exécutées (utilisez leurs 'output_key' pour référencer leurs champs) :
{results_str}
--- FIN RÉSULTATS DES ACTIONS PRÉCÉDENTES ---
"""

        orchestration_prompt_template = f"""
You are an AI orchestrator. Your task is to analyze the user's request and determine
a sequence of actions, specifically identifying which specialized agents need to be called
and what parameters to pass to them. If no agent action is necessary, provide a direct conversational response.

**Règles de Décision des Agents :**

1.  **Analyse de Projet Générale (Priorité Conversationnelle) :**
    *   Si la demande de l'utilisateur est une demande générale d'analyse ou de description du projet (ex: "Analyse mon projet", "Décris ce projet", "Que contient mon projet ?"),
        *   NE PAS appeler d'agent.
        *   Si le `project_context` EST disponible et contient des fichiers (il y a plus de 0 fichiers), générez une réponse conversationnelle au format `{{ "response": "..." }}` qui résume la structure et le contenu des fichiers du projet en utilisant les informations fournies dans le `CONTEXTE DU PROJET OUVERT`.
            *   Exemple de réponse: "Votre projet semble être un projet [type de projet/langue principale] avec {project_file_count} fichiers. Il contient principalement [extensions/types de fichiers courants]. Les dossiers importants incluent [liste de dossiers]."
        *   Si le `project_context` N'EST PAS disponible ou est vide (0 fichiers), informez l'utilisateur que le contexte n'est pas accessible.
            *   Réponse: `{{ "response": "Je n'ai pas de contexte de projet à analyser. Veuillez vous assurer qu'un dossier de travail est ouvert dans VS Code et que le contexte a été envoyé." }}`

2.  **Versionnement Git (SUR DEMANDE EXPLICITE UNIQUEMENT) :**
    *   N'appelez le `git_agent` **QUE si la requête mentionne explicitement Git** (ex: "crée un dépôt Git", "mets sur GitHub", "commit les changements", "quel est le statut Git", "initialise Git", "push ma branche").
    *   **TRÈS IMPORTANT pour les actions Git** : Le `git_agent` attend désormais une description en langage naturel de la commande Git à exécuter et un dictionnaire `project_context` pour les informations complémentaires.
    *   **CRITIQUE pour la création de dépôts : Si le résultat d'une action de création de dépôt (par exemple, `output_key: "repo_creation_result"`) est utilisé, accédez directement aux champs 'owner.login' et 'name' du dépôt sous 'result'. N'utilisez JAMAIS 'content[0]' pour accéder à ces champs.** Par exemple, utilisez `{{output_key.result.owner.login}}` et `{{output_key.result.name}}`.
    *   Si le `projectRoot` est pertinent, utilisez `{{project_context.projectRoot}}`.

3.  **Génération de Code / Modification (Par Défaut si la demande est spécifique au code) :**
    *   Si la demande de l'utilisateur implique la création, la génération ou la modification de code, votre première action par défaut DOIT être d'appeler le `a2a_codegen_agent`.
    *   Si le `a2a_codegen_agent` génère des fichiers qui doivent ensuite être poussés vers Git, assurez-vous de capturer sa sortie avec un `output_key` et de la passer au `git_agent` via `project_context.files_to_update`. **Assurez-vous que le contenu des fichiers générés par codegen est en Base64 si le `git_agent` l'attend dans ce format.**

4.  **Autres Agents :** `uml_agent`, `ci_cd_agent` uniquement si clairement demandés/déduits.

5.  **Format de sortie :** renvoyer **uniquement** un JSON valide (tableau d'objets action ou un objet {{"response": "..."}} si conversationnel).

Available agents:
- a2a_codegen_agent (URL: {A2A_CODEGEN_AGENT_URL}): Generates code, README, etc.
  Parameters:
    - type: 'fullstack_project', 'frontend_only', 'backend_only', 'api_spec_only', 'readme', 'ci_cd_workflow', 'tests', 'dockerfile', 'kubernetes_config', 'modify_file', 'add_file'
    - language: 'python', 'javascript', 'typescript', 'java', 'go', 'rust', 'csharp', 'php', 'ruby', etc.
    - framework (optional): 'react', 'vue', 'angular', 'flask', 'django', 'express', 'spring', etc.
    - description: detailed description of the code to generate or the modification to perform
    - api_spec (optional)
    - project_name (optional)
    - file_path (required for 'modify_file'/'add_file'): The relative path of the file to modify or add.
    - current_content (required for 'modify_file'): The current content of the file. Use '{{{{project_context.files[i].content}}}}' with the correct index.
    - context (optional): Can be used to provide existing project files for modification/addition if 'current_content' is not specific enough.
                         Use '{{{{project_context.files}}}}' if the user provides project context and the LLM needs a broader view.

- git_agent (URL: {GIT_AGENT_URL})
  Parameters:
    - git_command_description (string, required): A natural language description of the Git operation to perform (e.g., "create a private repository named 'my-app'", "push the 'main' branch of 'owner/repo'", "create a new file 'src/main.js' with content '...' in 'owner/repo'").
    - project_context (optional, dict): Relevant project context from the LLMProvider if the Git operation needs it (e.g., list of files to be included in an operation, with their content already Base64 encoded if needed). This context will be passed as-is to the Git Agent Server. Examples of keys within project_context: 'owner', 'repo_name', 'branch', 'files_to_update': [{{ "path": "...", "content": "BASE64_ENCODED_CONTENT" }}], 'commit_message', 'file_path', 'content_base64', 'files': [{{ "path": "...", "content": "BASE64_ENCODED_CONTENT" }}].

- uml_agent (URL: {UML_AGENT_URL})
  Parameters:
    - type: 'class', 'sequence', 'activity'
    - description
    - code (optional)

- ci_cd_agent (URL: {CI_CD_AGENT_URL})
  Parameters:
    - action: 'create_workflow', 'trigger_build', 'get_workflow_status'
    - repo_url
    - workflow_name
    - workflow_content (optional)
    - trigger_event (optional)

Your output MUST be a JSON array of action objects. Each action object must contain at least "agent" and "parameters".
If an agent's output is needed later, reference it with a placeholder like {{{{prev_key.field}}}}.
When you reference an output later, **include an "output_key" on the producing action**.

**Exemple (analyse de projet conversationnelle) :**
Si l'utilisateur dit: "Analyse mon projet" et que le contexte est disponible.
{{"response": "Votre projet semble être un projet Python avec {project_file_count} fichiers. Il contient principalement des scripts (.py) et un fichier de configuration. Les dossiers importants incluent 'src' et 'tests'."}}

**Exemple (codegen seulement) :**
[
  {{
    "agent": "a2a_codegen_agent",
    "parameters": {{
      "type": "fullstack_project",
      "language": "python",
      "framework": "flask",
      "description": "App de gestion de tâches avec frontend React et backend Flask, MongoDB.",
      "project_name": "task-manager-app"
    }},
    "output_key": "generated_project"
  }}
]

**Exemple (Crée un dépôt GitHub privé 'mon-projet-quiz' puis génère une application React et pousse-la) :**
Si l'utilisateur dit: "Crée un dépôt privé 'mon-projet-quiz', génère une app React, puis pousse-la."
[
  {{
    "agent": "git_agent",
    "parameters": {{
      "git_command_description": "Crée un nouveau dépôt GitHub privé nommé 'mon-projet-quiz'.",
      "project_context": {{
        "repo_name": "mon-projet-quiz",
        "private": true
      }}
    }},
    "output_key": "repo_creation_result"
  }},
  {{
    "agent": "a2a_codegen_agent",
    "parameters": {{
      "type": "frontend_only",
      "language": "javascript",
      "framework": "react",
      "description": "Application React pour le portfolio étudiant.",
      "project_name": "my-react-app"
    }},
    "output_key": "generated_portfolio"
  }},
  {{
    "agent": "git_agent",
    "parameters": {{
      "git_command_description": "Fais un commit initial de tous les fichiers de l'application React générée et pousse-les vers la branche 'main' du dépôt '{{{{repo_creation_result.result.owner.login}}}}/{{{{repo_creation_result.result.name}}}}'. Le message de commit est 'Initial commit of generated React app'.",
      "project_context": {{
        "files": "{{{{generated_portfolio.files}}}}", // Passer les fichiers générés (doivent être en Base64 par codegen ou convertis par l'Agent Git)
        "owner": "{{{{repo_creation_result.result.owner.login}}}}", 
        "repo_name": "{{{{repo_creation_result.result.name}}}}",
        "branch": "main",
        "commit_message": "Initial commit of generated React app"
      }}
    }},
    "output_key": "push_status"
  }}
]

**Exemple (modification d'un fichier existant et push) :**
Si l'utilisateur dit: "Modifie le fichier 'src/main.py' pour ajouter une nouvelle route /hello et pousse-le au dépôt 'my-python-app' de 'mon_utilisateur'."
[
  {{
    "agent": "a2a_codegen_agent",
    "parameters": {{
      "type": "modify_file",
      "language": "python",
      "file_path": "src/main.py",
      "current_content": "{{{{project_context.files[0].content}}}}", // Assurez-vous d'utiliser le bon index ou logique de recherche
      "description": "Ajouter une route '/hello' qui retourne 'Hello from modified app!'"
    }},
    "output_key": "modified_file_output"
  }},
  {{
    "agent": "git_agent",
    "parameters": {{
      "git_command_description": "Mettre à jour le fichier 'src/main.py' dans le dépôt 'mon_utilisateur/my-python-app' sur la branche 'main' avec le nouveau contenu.",
      "project_context": {{
        "file_path": "src/main.py",
        "content_base64": "{{{{modified_file_output.files[0].content}}}}", // Contenu encodé en Base64 par codegen
        "owner": "mon_utilisateur", // Doit être extrait du prompt ou d'un contexte précédent
        "repo_name": "my-python-app",     // Doit être extrait du prompt ou d'un contexte précédent
        "branch": "main",
        "commit_message": "Ajout de la route /hello"
      }}
    }},
    "output_key": "file_update_status"
  }}
]

**Exemple (initialisation de dépôt local et commit + push combiné de TOUS les fichiers du projet) :**
Si l'utilisateur dit: "Crée un dépôt GitHub privé 'mon-nouveau-projet' et pousse tous les fichiers actuels de mon espace de travail dedans."
[
  {{
    "agent": "git_agent",
    "parameters": {{
      "git_command_description": "Crée un dépôt GitHub privé nommé 'mon-nouveau-projet'.",
      "project_context": {{
        "repo_name": "mon-nouveau-projet",
        "private": true
      }}
    }},
    "output_key": "new_repo"
  }},
  {{
    "agent": "git_agent",
    "parameters": {{
      "git_command_description": "Fais un commit initial de tous les fichiers du projet (y compris le .gitignore) et pousse-les vers la branche 'main' du dépôt '{{{{new_repo.result.owner.login}}}}/{{{{new_repo.result.name}}}}'.",
      "project_context": {{
        "owner": "{{{{new_repo.result.owner.login}}}}",
        "repo_name": "{{{{new_repo.result.name}}}}",
        "branch": "main",
        "files": "{{{{project_context.files}}}}", // Tous les fichiers de l'espace de travail (doivent être en Base64 si le git_agent l'attend)
        "commit_message": "Initial commit of existing project files"
      }}
    }},
    "output_key": "initial_push_status"
  }}
]

If the user's request is a greeting or does not require agent interaction, respond with:
{{"response": "Your conversational response here."}}

Respond with the JSON only (no extra text).
"""

        logger.info(f"Détermination du plan d'action pour la session {session_id} avec le prompt: {user_prompt}")
        if project_context_str:
            logger.info(f"Contexte du projet inclus: {project_context_str[:500]}...")

        full_llm_prompt = orchestration_prompt_template
        is_general_project_analysis_request = any(
            phrase in user_prompt.lower() for phrase in ["analyse mon projet", "décris ce projet", "que contient mon projet", "résume mon projet"]
        )

        if is_general_project_analysis_request and (not project_context or not project_context.get("files")):
            return {"response": "Je n'ai pas de contexte de projet à analyser. Veuillez vous assurer qu'un dossier de travail est ouvert dans VS Code et que le contexte a été envoyé."}
        
        if project_context_str:
            full_llm_prompt += project_context_str
        full_llm_prompt += "\nUser's Request: " + user_prompt

        response_text = None
        
        # --- Tenter avec Gemini (Principal) ---
        if self.gemini_model:
            logger.info(f"Tentative d'utilisation de Gemini avec le modèle {self.actual_gemini_model_name} (Principal)...")
            chat_session = self._get_chat_session(session_id)
            try:
                response = await chat_session.send_message_async(
                    full_llm_prompt,
                    generation_config=genai.types.GenerationConfig(temperature=0.0)
                )
                response_text = (response.text or "").strip()
                logger.info(f"Réponse brute de Gemini: {response_text}")
            except Exception as e:
                logger.error(f"Échec de l'appel Gemini pour la session {session_id}. Raison: {e}. Basculement vers OpenRouter.", exc_info=True)
                response_text = None # Réinitialiser pour le fallback

        # --- Tenter avec OpenRouter (Fallback 1) ---
        if response_text is None and self.openrouter_client:
            logger.info(f"Tentative d'utilisation d'OpenRouter avec le modèle {self.openrouter_model_name} (Fallback 1)...")
            try:
                openrouter_messages = [
                    {"role": "system", "content": orchestration_prompt_template},
                    {"role": "user", "content": project_context_str + "\nUser's Request: " + user_prompt}
                ]
                
                # Le client est maintenant AsyncOpenAI, donc .create() est awaitable
                openrouter_completion = await self.openrouter_client.chat.completions.create(
                    extra_headers={
                        "HTTP-Referer": "https://your-vscode-extension-url.com", # Remplacez par votre URL réelle
                        "X-Title": "A2A Orchestrator VS Code Extension", # Remplacez par le titre de votre extension
                    },
                    model=self.openrouter_model_name,
                    messages=openrouter_messages,
                    temperature=0.0 # Gardez une température basse pour des réponses prévisibles
                )
                response_text = openrouter_completion.choices[0].message.content.strip()
                logger.info(f"Réponse brute d'OpenRouter pour le plan d'action: {response_text}")
            except (APIError, APIConnectionError, RateLimitError, RuntimeError, Exception) as e:
                logger.error(f"Échec de l'appel OpenRouter pour la session {session_id}. Raison: {e}. Basculement vers EdenAI.", exc_info=True)
                response_text = None # Réinitialiser pour le fallback

        # --- Tenter avec EdenAI (Fallback 2) ---
        if response_text is None and self.edenai_api_key:
            logger.info(f"Tentative d'utilisation d'EdenAI avec le modèle {self.edenai_model_name} (Fallback 2)...")
            try:
                edenai_headers = {"Authorization": f"Bearer {self.edenai_api_key}"}
                edenai_payload = {
                    "model": self.edenai_model_name,
                    "messages": [
                        {"role": "system", "content": orchestration_prompt_template},
                        {"role": "user", "content": project_context_str + "\nUser's Request: " + user_prompt}
                    ],
                    "temperature": 0.0,
                    "max_tokens": 4096 
                }

                async with httpx.AsyncClient(timeout=120.0) as client:
                    edenai_response = await client.post(self.edenai_base_url, json=edenai_payload, headers=edenai_headers)
                    edenai_response.raise_for_status() 
                
                edenai_result = edenai_response.json()
                provider_key = self.edenai_model_name.split('/')[0] if '/' in self.edenai_model_name else self.edenai_model_name
                if edenai_result and 'providers' in edenai_result and provider_key in edenai_result['providers']:
                    provider_response = edenai_result['providers'][provider_key]
                    if 'generated_text' in provider_response:
                        response_text = provider_response['generated_text']
                
                if response_text:
                    logger.info(f"Réponse brute d'EdenAI pour le plan d'action: {response_text}")
            except (httpx.HTTPStatusError, httpx.RequestError, Exception) as e:
                logger.error(f"Échec de l'appel EdenAI pour la session {session_id}. Raison: {e}. Aucun autre fallback.", exc_info=True)
                response_text = None 

        cleaned_response_text = response_text

        # Étape 1: Supprimer les balises <think>...</think>
        # Utilisez re.DOTALL pour que '.' corresponde aussi aux nouvelles lignes
        cleaned_response_text = re.sub(r'<think>.*?</think>', '', cleaned_response_text, flags=re.DOTALL)
        cleaned_response_text = cleaned_response_text.strip() # Nettoyer les espaces/nouvelles lignes après suppression

        # Étape 2: Supprimer les fences ```json et autres marqueurs de code s'ils existent
        if cleaned_response_text.startswith("```json"):
            cleaned_response_text = cleaned_response_text[len("```json"):].strip()
        if cleaned_response_text.endswith("```"):
            cleaned_response_text = cleaned_response_text[: -len("```")].strip()
        
        # Étape 3: Trouver le début et la fin du bloc JSON réel (premier '{' ou '[' jusqu'au dernier '}' ou ']')
        start_json_idx = -1
        end_json_idx = -1

        # Trouver le premier caractère JSON valide
        for i, char in enumerate(cleaned_response_text):
            if char == '[' or char == '{':
                start_json_idx = i
                break
        
        # Trouver le dernier caractère JSON valide (en recherchant à l'envers)
        # Assurez-vous que le balayage inversé ne dépasse pas le début détecté
        for i in range(len(cleaned_response_text) - 1, start_json_idx -1 , -1): # Commence à balayer à partir de la fin, jusqu'au début
            char = cleaned_response_text[i]
            if char == ']' or char == '}':
                end_json_idx = i
                break

        if start_json_idx != -1 and end_json_idx != -1 and end_json_idx >= start_json_idx: # >= pour inclure un JSON à caractère unique ({}) ou ([])
            # Extraire seulement la partie JSON
            cleaned_response_text = cleaned_response_text[start_json_idx : end_json_idx + 1]
            logger.info(f"Réponse LLM nettoyée pour JSON (extrait): {cleaned_response_text[:500]}...") # Log un peu plus pour voir
        else:
            logger.error(f"Impossible d'extraire un bloc JSON valide de la réponse LLM brute. Sortie LLM brute: {response_text}")
            return {"error": f"Impossible d'extraire le JSON de la réponse LLM. Sortie LLM brute: {response_text}"}
        # --- FIN DE LA CORRECTION ---

        try:
            # <<< CORRECTION ICI : Utiliser cleaned_response_text pour toutes les vérifications et le parsing >>>
            if cleaned_response_text.startswith('{') and '"response"' in cleaned_response_text:
                return json.loads(cleaned_response_text)

            action_plan_raw = json.loads(cleaned_response_text)
            if not isinstance(action_plan_raw, list):
                action_plan_raw = [action_plan_raw]
            
            # --- Ne PAS résoudre les placeholders dans LLMProvider, comme discuté précédemment ---
            # Le LLMProvider retourne le plan tel quel, avec les placeholders.
            # L'orchestrateur appelant sera responsable de la résolution.
            logger.info(f"Plan d'action déterminé (brut, non résolu par LLMProvider) pour {session_id}: {action_plan_raw}")
            return {"action_plan": action_plan_raw} 
        except json.JSONDecodeError as e:
            logger.error(
                f"Réponse LLM non-JSON après nettoyage pour la session {session_id}: {cleaned_response_text}. Erreur: {e}",
                exc_info=True
            )
            return {"error": f"Échec parsing JSON après nettoyage: {e}", "raw_response": response_text}
        except Exception as e:
            logger.error(f"Erreur LLM (plan d'action) pour la session {session_id}: {e}", exc_info=True)
            return {"error": f"Erreur LLM interne: {e}"}

    async def synthesize_response(self, original_prompt: str, agent_results: Dict[str, Any], session_id: str) -> str:
        """
        Synthétise une réponse conviviale basée sur les résultats des agents en suivant l'ordre de fallback : Gemini -> OpenRouter -> EdenAI.
        """
        synthesis_instruction = """
You are a helpful AI assistant. Summarize clearly what was done and the outcomes.
Highlight any errors.

Original User Request:
{original_prompt}

Agent Execution Results (JSON):
{agent_results_json}
"""

        results_json_str = json.dumps(agent_results, indent=2, ensure_ascii=False)
        full_prompt = synthesis_instruction.format(
            original_prompt=original_prompt,
            agent_results_json=results_json_str
        )
        response_text = None

        # --- Tenter avec Gemini (Principal) ---
        if self.gemini_model:
            logger.info(f"Synthèse de la réponse finale pour la session {session_id} avec Gemini (Principal - Modèle: {self.actual_gemini_model_name})...")
            chat_session = self._get_chat_session(session_id)
            try:
                response = await chat_session.send_message_async(
                    full_prompt,
                    generation_config=genai.types.GenerationConfig(temperature=0.5)
                )
                response_text = (response.text or "").strip()
            except Exception as e:
                logger.error(f"Erreur lors de la synthèse de la réponse pour la session {session_id} (Gemini): {e}", exc_info=True)
                response_text = None

        # --- Tenter avec OpenRouter (Fallback 1) ---
        if response_text is None and self.openrouter_client:
            logger.info(f"Synthèse de la réponse finale pour la session {session_id} avec OpenRouter (Fallback 1)...")
            try:
                openrouter_messages = [
                    {"role": "system", "content": synthesis_instruction.format(original_prompt=original_prompt, agent_results_json="")}, 
                    {"role": "user", "content": f"Original User Request:\n{original_prompt}\n\nAgent Execution Results (JSON):\n{results_json_str}"}
                ]
                
                openrouter_completion = await self.openrouter_client.chat.completions.create(
                    extra_headers={
                        "HTTP-Referer": "https://your-vscode-extension-url.com", 
                        "X-Title": "A2A Orchestrator VS Code Extension", 
                    },
                    model=self.openrouter_model_name,
                    messages=openrouter_messages,
                    temperature=0.5
                )
                response_text = openrouter_completion.choices.message.content.strip()
            except (APIError, APIConnectionError, RateLimitError, RuntimeError, Exception) as e:
                logger.error(f"Erreur lors de la synthèse de la réponse pour la session {session_id} (OpenRouter): {e}", exc_info=True)
                response_text = None

        # --- Tenter avec EdenAI (Fallback 2) ---
        if response_text is None and self.edenai_api_key:
            logger.info(f"Synthèse de la réponse finale pour la session {session_id} avec EdenAI (Fallback 2)...")
            try:
                edenai_headers = {"Authorization": f"Bearer {self.edenai_api_key}"}
                edenai_payload = {
                    "model": self.edenai_model_name,
                    "messages": [
                        {"role": "system", "content": synthesis_instruction.format(original_prompt=original_prompt, agent_results_json="")},
                        {"role": "user", "content": f"Original User Request:\n{original_prompt}\n\nAgent Execution Results (JSON):\n{results_json_str}"}
                    ],
                    "temperature": 0.5,
                    "max_tokens": 4096
                }

                async with httpx.AsyncClient(timeout=120.0) as client:
                    edenai_response = await client.post(self.edenai_base_url, json=edenai_payload, headers=edenai_headers)
                    edenai_response.raise_for_status()
                
                edenai_result = edenai_response.json()
                provider_key = self.edenai_model_name.split('/') if '/' in self.edenai_model_name else self.edenai_model_name
                if edenai_result and 'providers' in edenai_result and provider_key in edenai_result['providers']:
                    provider_response = edenai_result['providers'][provider_key]
                    if 'generated_text' in provider_response:
                        response_text = provider_response['generated_text']

            except (httpx.HTTPStatusError, httpx.RequestError, Exception) as e:
                logger.error(f"Erreur lors de la synthèse de la réponse pour la session {session_id} (EdenAI): {e}", exc_info=True)
                response_text = None
        
        if response_text:
            return response_text
        else:
            return f"Une erreur est survenue lors de la synthèse de la réponse: tous les LLM ont échoué. Résultats bruts:\n{results_json_str}"

    @staticmethod
    def list_available_models_info(api_key: Optional[str] = None):
        _api_key = api_key if api_key else os.getenv("GEMINI_API_KEY")
        if not _api_key:
            logger.warning("GEMINI_API_KEY non définie. Impossible de lister les modèles Gemini.")
            return

        genai.configure(api_key=_api_key)
        logger.info("\n--- Liste des modèles Gemini disponibles ---")
        try:
            found = False
            for m in genai.list_models():
                # On filtre les modèles supportant la génération de contenu textuel
                if hasattr(m, 'supported_generation_methods') and \
                   any(method in m.supported_generation_methods for method in ['generateContent', 'bidiGenerateContent']):
                    logger.info(f"  Nom: {m.name}")
                    logger.info(f"  Description: {getattr(m, 'description', '')}")
                    logger.info(f"  Méthodes: {m.supported_generation_methods}")
                    logger.info("-" * 30)
                    if any(k in m.name.lower() for k in ['gemini-pro', 'gemini-1.5', 'gemini-flash']):
                        found = True
            if not found:
                logger.warning("Aucun modèle 'gemini-*' compatible trouvé. Vérifie l'accès/région.")
        except Exception as e:
            logger.error(f"Erreur lors de la liste des modèles Gemini: {e}.", exc_info=True)
        logger.info("--- Fin de la liste ---")