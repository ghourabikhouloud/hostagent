# # host_agent/agent_registry.py
# import os
# import logging
# from typing import Dict, Any

# logger = logging.getLogger(__name__)

# AGENT_CONFIG: Dict[str, str] = {
#     "a2a_codegen_agent": "A2A_CODEGEN_AGENT_URL",
#     "git_agent": "GIT_AGENT_URL",
#     "uml_agent": "UML_AGENT_URL",
#     "ci_cd_agent": "CI_CD_AGENT_URL",
# }

# def get_agent_url(agent_name: str) -> str:
#     env_var_key = AGENT_CONFIG.get(agent_name)
#     if not env_var_key:
#         raise ValueError(f"Agent '{agent_name}' not found in registry.")
    
#     url = os.getenv(env_var_key)
#     if not url:
#         raise ValueError(f"Environment variable '{env_var_key}' for agent '{agent_name}' is not set.")
    
#     logger.debug(f"Retrieved URL for {agent_name}: {url}")
#     return url
# host_agent/agent_registry.py
import os
import logging
from typing import Dict, Any

logger = logging.getLogger(__name__)

# Assurez-vous d'avoir ces variables définies dans votre fichier .env du Host Agent
AGENT_CONFIG: Dict[str, str] = {
    "a2a_codegen_agent": "A2A_CODEGEN_BRIDGE_CLIENT_URL", # <<< MODIFICATION ICI
    "git_agent": "A2A_GIT_BRIDGE_HTTP_URL", # Exemple
    "uml_agent": "UML_AGENT_URL", # Exemple
    "ci_cd_agent": "CI_CD_AGENT_URL", # Exemple
}

def get_agent_url(agent_name: str) -> str:
    env_var_key = AGENT_CONFIG.get(agent_name)
    if not env_var_key:
        raise ValueError(f"Agent '{agent_name}' not found in registry.")

    url = os.getenv(env_var_key)
    if not url:
        raise ValueError(f"Environment variable '{env_var_key}' for agent '{agent_name}' is not set.")

    logger.debug(f"Retrieved URL for {agent_name}: {url}")
    return url