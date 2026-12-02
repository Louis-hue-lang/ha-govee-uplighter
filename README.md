# Govee Uplighter (local)

Intégration Home Assistant pour les lampadaires Govee **H60B0** (Uplighter) et **H6076** (Floor Lamp Basic), entièrement en réseau local : pas de cloud Govee, pas de clé API, pas de compte.

L'API officielle de Govee ne règle la lampe que d'un bloc : un seul blanc pour le plafond et le bas, une couleur qui recolore aussi l'anneau, pas de débit. Cette intégration envoie les commandes que l'app Govee Home utilise elle-même, zone par zone.

| Entité | Réglages |
|---|---|
| `light.<nom>` | marche / arrêt, luminosité générale |
| `light.<nom>_ondulante` | plafond : marche / arrêt, luminosité, couleur, blanc 2700–6500 K |
| `light.<nom>_laterale` | anneau : marche / arrêt, luminosité, couleur, blanc ; attribut `segments` |
| `light.<nom>_inferieure` | lampe du bas : marche / arrêt, luminosité, blanc |
| `number.<nom>_debit` | vitesse des ondulations, 0 (figées) à 100 |

Action `govee_uplighter.set_segments` sur la lumière Latérale : couleur, blanc ou luminosité de certains des 8 segments (numérotés 1 à 8).

### H6076 Floor Lamp Basic

| Entité | Réglages |
|---|---|
| `light.<nom>` | marche / arrêt, luminosité, couleur, blanc 2200–6500 K ; attributs `segments`, `gradient`, `mode` |
| `switch.<nom>_degrade` | fondu continu entre les couleurs des segments |

`govee_uplighter.set_segments` sur cette lumière : couleur ou luminosité des segments 1 (en bas) à 7.

## Synchro des lampes

Liste « Synchro des lampes », présente sur chaque lampe et commune à toutes : « Désactivée », ou le nom de la lampe **meneuse**. Les autres lampes suivent alors la meneuse (marche / arrêt, luminosité générale, teinte principale) ; en changer les recale aussitôt sur elle. Régler une lampe suiveuse ne modifie pas la meneuse. Entre un H60B0 et un H6076, la teinte passe de l'Ondulante (plafond) à toute la colonne, et inversement ; l'anneau, la lampe du bas, les segments, le dégradé et le débit restent propres à chaque lampe. Un H6076 en blanc sous 2700 K donne 2700 K sur le H60B0, son minimum.

La carte `custom:govee-sync-card` de [ha-govee-lamp-card](https://github.com/Louis-hue-lang/ha-govee-lamp-card) l'affiche en interrupteur à 3 positions.

### Suiveuse éteinte quand la meneuse est débranchée

La Synchro ne recopie que les commandes passées par Home Assistant. Pour qu'une lampe suiveuse s'éteigne aussi quand la meneuse est éteinte par son bouton, par l'app Govee ou **débranchée**, il faut voir la meneuse disparaître :

- **Matter** (si la lampe y est aussi reliée) voit vite un arrêt par bouton ou app, mais peut mettre plusieurs minutes à voir une lampe débranchée ;
- un **Ping** (intégration officielle Ping sur l'adresse IP de la meneuse), relancé toutes les 10 s, voit un débranchement en 10 à 15 s (constaté sur un H60B0).

L'intégration ne peut pas interroger elle-même les lampes : elles répondent à `devStatus` sur le port 4002, déjà tenu par l'intégration Govee cloud, et depuis un port source aléatoire.

Exemple (H60B0 meneur « Lampadaire », H6076 suiveur ; `binary_sensor.lampadaire_branche` = Ping du H60B0, `light.h60b0` = sa lumière Matter) :

```yaml
- alias: "Synchro : la colonne suit l'extinction du lampadaire"
  mode: single
  triggers:
    - trigger: state            # bouton ou app (pas au démarrage de HA)
      entity_id: light.h60b0
      to: "off"
      not_from: [unavailable, unknown]
    - trigger: state            # débranché : le Ping ne répond plus
      entity_id: binary_sensor.lampadaire_branche
      from: "on"
      to: "off"
    - trigger: state            # Matter, s'il le voit avant
      entity_id: light.h60b0
      from: "on"
      to: unavailable
      for: { seconds: 10 }
  conditions:
    - condition: state
      entity_id: select.lampadaire_synchro_des_lampes
      state: Lampadaire
  actions:
    - action: light.turn_off
      target: { entity_id: light.lampe_colonne }

- alias: "Synchro : Ping du lampadaire toutes les 10 s"
  mode: single
  triggers:
    - trigger: time_pattern
      seconds: "/10"
  conditions:
    - condition: state
      entity_id: select.lampadaire_synchro_des_lampes
      state: Lampadaire
  actions:
    - action: homeassistant.update_entity
      target: { entity_id: binary_sensor.lampadaire_branche }
```

La suiveuse ne se rallume pas d'elle-même au retour de la meneuse.

## Règles du H60B0

- Deux zones au plus : en allumer une troisième éteint celle allumée depuis le plus longtemps.
- La lampe du bas n'a que du blanc (une couleur l'éteindrait) ; les blancs sont bornés à 2700–6500 K.
- Les commandes rapprochées (une scène) partent en un seul envoi, espacées d'au moins 150 ms.
- La lampe ne dit pas quelles zones sont allumées : l'état affiché est le dernier réglage envoyé depuis Home Assistant. Après un changement dans l'app Govee, refaire le réglage voulu depuis Home Assistant.

## Installation

1. App Govee Home → lampe → ⚙️ → activer **Contrôle LAN**.
2. Réserver l'adresse IP de la lampe sur la box (sinon : Paramètres → Appareils et services → Govee Uplighter → Reconfigurer).
3. Marketplace / HACS → dépôts personnalisés → ce dépôt, catégorie « Integration », télécharger, redémarrer.
4. Paramètres → Appareils et services → Ajouter → « Govee Uplighter (local) » → modèle et adresse IP.

## Crédits

Le protocole (H60B0 : trames `33 30`, `33 05 2c`, règles des zones ; segments : `33 05 15` ; délais) vient de [SamWiIIiams/govee-lan-bridge](https://github.com/SamWiIIiams/govee-lan-bridge) (MIT), qui l'a relevé dans le trafic Bluetooth de l'app Govee. Non affilié à Govee ; une mise à jour du micrologiciel pourrait changer ces commandes.
