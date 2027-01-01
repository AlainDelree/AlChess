# Changelog — Issue #562

## Règle udev — ne plus ouvrir l'échiquier à tous les comptes du PC

**VERDICT : succès.**

### Contexte

`install.sh` et `bootstrap_linux.sh` écrivaient chacun leur propre règle udev, sous des noms différents (`99-chessnut.rules`, `99-chessnut-alchess.rules`), toutes deux en `MODE="0666"` : l'échiquier devenait accessible en lecture/écriture à **tous** les comptes du PC, pas seulement à l'utilisateur connecté. `scripts/detect_chessnut.py` ajoutait en plus des règles dans un troisième fichier (`99-chessnutair.rules`). Un fichier numéroté `99-*` ne peut de toute façon pas bénéficier du mécanisme `uaccess` de logind (qui n'agit qu'en amont de `73-seat-late.rules`).

### Règle commune

Une seule règle, partagée par les deux scripts et par `scripts/detect_chessnut.py` : `/etc/udev/rules.d/70-chessnut.rules` (sous 73), contenu repris tel quel depuis `70-chessnut.rules.example` (renommé depuis `99-chessnutair.rules.example`) — couvre `usb` et `hidraw`, `TAG+="uaccess"` au lieu de `MODE="0666"`, réglages d'alimentation (`power/control`, `power/autosuspend`) conservés. Règle restée vendor-wide (`idVendor=="2d80"`, sans filtre `idProduct`), comme `install.sh` le faisait déjà pour son ancienne règle.

`install.sh` et `bootstrap_linux.sh` suppriment désormais (`sudo rm -f`) les trois anciens fichiers (`99-chessnut.rules`, `99-chessnut-alchess.rules`, `99-chessnutair.rules`) avant d'écrire la nouvelle règle — sans quoi un ancien fichier 0666 resterait actif sur un PC déjà installé et réouvrirait l'accès. Le contrôle « règles déjà en place » d'`install.sh` refuse désormais un contenu `0666` ou la présence d'un ancien fichier, et suit le nouveau nom.

### Documentation alignée

`INSTALLATION_ALCHESS.md`, `INSTALLATION/INSTALLATION_NICLINK.md`, `INSTALLATION/CONFIGURATION_SYSTEME.md`, `fix_permissions_linux.md` et `make_release.sh` (liste blanche du paquet de release) mis à jour avec le nouveau nom de fichier et le nouveau contenu (plus de `MODE="0666"`) ; les notes « crw-rw-rw- » attendu sur `/dev/hidraw*` remplacées par l'explication de l'ACL `uaccess` (`+` final, `getfacl`).

### Choix pris en cas de doute

- La règle vendor-wide de la section 4 d'`INSTALLATION_ALCHESS.md` couvrant déjà tous les `idProduct`, l'ajout manuel par `idProduct` (section 4bis, et `scripts/detect_chessnut.py`) devient redondant pour l'accès — laissé en place tel quel (inchangé dans sa logique, juste le nom de fichier), car il sert aussi à la reconnaissance logicielle du modèle (`PRODUCT_IDS`), hors périmètre de cette tâche.
- Le point sudoers relevé par l'audit du commit 3dbeceb n'a pas été traité ici, comme demandé.
