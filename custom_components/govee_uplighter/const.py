"""Constantes de l'intégration Govee Uplighter (local)."""
from __future__ import annotations

DOMAIN = "govee_uplighter"
DEFAULT_NAME = "Lampadaire Govee"
CONF_MODEL = "model"
# Modèle -> famille de commandes ; les entrées créées avant le choix du modèle sont des H60B0
MODELS = {"H60B0": "sections", "H6076": "segments"}
DEFAULT_MODEL = "H60B0"
LAMP_PORT = 4003
MIN_GAP = 0.15  # s : un message arrivé pendant que la lampe traite le précédent peut être perdu
MAX_FRAMES = 12  # la lampe a ignoré en bloc des messages de 24 trames
BATCH_WINDOW = 0.15  # s : les commandes aussi rapprochées (une scène HA) forment un seul changement
POLL_INTERVAL = 5.0  # s : devStatus envoyé à la lampe (réponse renvoyée vers notre port d'envoi)
OFFLINE_AFTER = 15.0  # s sans réponse : lampe débranchée ou hors réseau, entités indisponibles
STATUS_QUIET = 3.0  # s après un envoi pendant lesquels une réponse d'état peut encore être ancienne
POWER_RESEND_DELAY = 1.0  # s : marche / arrêt renvoyé une fois après ce délai (paquet parfois perdu)
SIGNAL_UPDATE = f"{DOMAIN}_update_{{}}"
SIGNAL_SYNC = f"{DOMAIN}_sync"
SYNC_OFF = "Désactivée"  # option « pas de lampe meneuse » de la Synchro
