# Changelog — Issue #563

## Installeurs Windows — vérifier Stockfish et Visual C++ avant de les exécuter (SEC-022)

**VERDICT : succès.**

### Contexte

Audit du commit 3dbeceb (SEC-022) : `installer-exe/alchess_setup.nsi` et `install_alchess.ps1` téléchargeaient Stockfish et le runtime Visual C++ puis les exécutaient sans la moindre vérification, depuis des adresses « dernière version » qui changent sans prévenir.

### Stockfish — version figée, empreinte vérifiée avant extraction

Version retenue : **sf_19** (dernière release stable du dépôt officiel au moment de l'issue ; `sf_19-dev-*` est une pré-release, écartée). Empreinte SHA-256 (téléchargée depuis `official-stockfish/Stockfish`, calculée localement, et comparée au champ `digest` publié par l'API GitHub — identique) :

```
stockfish-windows-x86-64-universal.zip : 3c8bf1f9ea66a09350a40df4f632288285ac206d99f33ab5842c408fc30b48a7
```

**Adaptation assumée** (prévue par l'issue si les fichiers attendus n'existent pas sous ce nom) : jusqu'à sf_18, Stockfish publiait 3 binaires Windows x86-64 par variante CPU (avx2/sse41-popcnt/base) — d'où la cascade `TestAvx2Support`/`try_avx2`/`try_sse41`/`try_base` qui existait dans les deux installeurs. Depuis sf_19, un seul binaire « universal » gère le choix du jeu d'instructions au démarrage : il n'y a donc plus qu'un seul fichier Windows à vérifier/télécharger. La cascade est retirée dans les deux fichiers (plus de `Test-Avx2Support`/`TestAvx2Support`/`HasAvx2`) ; le test d'exécution réel (`Invoke-StockfishProbe`/`ProbeStockfish`) est conservé comme filet de sécurité. Vérifié par téléchargement réel + `unzip -l` : le zip s'extrait bien en `stockfish/stockfish-windows-x86-64-universal.exe`, compatible avec les motifs `stockfish*.exe` déjà utilisés par les deux installeurs.

Empreinte vérifiée **avant** toute extraction : `Test-FileSha256` (PowerShell, `Get-FileHash`) et `VerifyFileSha256` (NSIS, via `certutil -hashfile`, outil natif Windows — aucun plugin NSIS supplémentaire). En cas d'écart : rien n'est extrait ni exécuté, le fichier téléchargé est supprimé, message clair affiché.

### Visual C++ — signature Authenticode vérifiée avant exécution

Adresse conservée (demande explicite de l'issue) : `https://aka.ms/vs/17/release/vc_redist.x64.exe`. Avant exécution, vérification que la signature Authenticode est valide ET émise par Microsoft : `Test-MicrosoftSignature` (PowerShell, `Get-AuthenticodeSignature`) et `VerifyVCRedistSignature` (NSIS — écrit un court script PowerShell temporaire appelant la même cmdlet, plutôt qu'une ligne `-Command` imbriquée dans `cmd /c`, pour éviter l'échappement de guillemets sur trois niveaux). Même règle en cas d'échec : rien n'est exécuté, fichier supprimé, message clair.

Dans les deux installeurs, une vérification qui ne peut **pas** se faire (outil indisponible, fichier illisible) est traitée comme un échec, jamais comme une réussite implicite.

### Documentation du changement de version

Bloc de commentaires dédié dans les deux fichiers (près des constantes `$STOCKFISH_*` / `SF_*`) : marche à suivre pour changer de version de Stockfish (adresses + empreintes, dans les deux fichiers à la fois).

### Test de cohérence (sans réseau)

`nicsoft/tests/test_issue563_stockfish_pin.py` : lit les deux fichiers installeurs tels quels (aucun réseau, aucune exécution) et échoue si la version, le nom d'asset ou l'empreinte SHA-256 diffèrent entre les deux, si l'empreinte n'a pas la forme d'un SHA-256, ou si l'URL pointe sur `releases/latest` plutôt que sur le tag figé.

### Reste à essayer sous Windows (jamais exécuté, ni les fichiers ni les extractions NSIS réels) :

1. Lancer `install_alchess.ps1` sur une machine sans Stockfish ni VC++, en conditions normales (réseau OK) : confirmer que le téléchargement, la vérification SHA-256, l'extraction et le test d'exécution de `stockfish-windows-x86-64-universal.exe` se déroulent sans erreur, et que `Get-AuthenticodeSignature` reconnaît bien `vc_redist.x64.exe` comme valide/Microsoft.
2. Provoquer un écart d'empreinte (modifier un octet du zip téléchargé avant l'étape de vérification, ou simuler un `Invoke-WebRequest` tronqué) pour confirmer que rien n'est extrait, que le fichier est supprimé, et que le message est clair.
3. Compiler `alchess_setup.nsi` sous Windows (ou avec `makensis` Linux comme fait ici) puis exécuter `AlChess_Setup.exe` en conditions normales : vérifier `VerifyFileSha256` (sortie réelle de `certutil -hashfile`, jamais exécutée ici) et `VerifyVCRedistSignature` (script PowerShell temporaire lancé via `nsExec`, jamais exécuté ici) — en particulier l'encodage du fichier `.ps1` écrit par `FileWrite` (ASCII/UTF-16, non vérifiable sous Linux) et le comportement de `certutil` sur un Windows en français (seule la ligne 2 de sa sortie est lue, supposée non localisée — à confirmer).
4. Vérifier le comportement quand `certutil` ou `powershell` sont indisponibles (ne devrait jamais se produire sur un Windows 10/11 standard, mais la branche "ERROR"/"INVALID" correspondante n'a pas pu être exercée en conditions réelles).
