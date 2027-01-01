; ============================================================================
;  alchess_setup.nsi  —  Installeur AlChess (phase 6 : finitions, code complet)
;
;  Installeur Windows compile (AlChess_Setup.exe), developpe EN PARALLELE de
;  install_alchess.ps1 (script PowerShell existant, non modifie).
;
;  --- ARCHITECTURE (decision prise, issue #52 / suite #50) --------------------
;  Le .exe reste CO-LOCALISE avec l'app extraite, exactement comme
;  install_alchess.ps1 aujourd'hui : l'utilisateur telecharge le ZIP de
;  release (qui contient deja le code + engines/), l'extrait, et lance le .exe
;  DEPUIS ce dossier. L'installeur ne "s'installe" donc PAS ailleurs : il
;  configure SUR PLACE. La racine de reference est $EXEDIR (le dossier du .exe),
;  equivalent NSIS de $scriptDir dans le .ps1.
;  => PAS d'installeur autonome qui telecharge le code de l'app (hors scope).
;
;  --- ETAT DES PHASES --------------------------------------------------------
;  Phase 1 (#50, #51, #56) : outillage NSIS valide, plugins Inetc
;                            (telechargement) et nsisunz (extraction ZIP)
;                            en place.
;  Phase 2 (#52) : vrai squelette (pages MUI2, sections vides).
;  Phase 3 (#53, #54) : Section "Verification Python" — portage de
;                        Get-Python312 en NSIS natif (3 strategies).
;  Phase 3bis (#60) : portage de Install-Python312 — si les 3 strategies de
;                     detection echouent, installation automatique de Python
;                     3.12 via winget (fonction InstallPython312NSIS), puis
;                     re-detection via TryScanStandardDirs (aveugle au PATH).
;                     Complete enfin le parcours "sans Python" qui plantait
;                     auparavant au lancement de l'app (venv jamais cree).
;  Phase 4 (#55, #56) : Section "Installation Stockfish" — portage de
;                        Install-Stockfish. Cascade CPU (avx2 ->
;                        sse41-popcnt -> base) retiree en phase 9 (#563) :
;                        depuis sf_19, un seul binaire Windows "universal" ;
;                        test d'execution reel conserve comme filet de
;                        securite. Extraction ZIP via plugin nsisunz (#56).
;  Phase 5 (#57) : Section "Runtime Visual C++" — portage de
;                  Install-VCRedist. Utilise ExecShell "open" pour declencher
;                  l'UAC (requireAdministrator dans le manifeste vc_redist),
;                  avec verification post-installation via MSVCP140.dll.
;  Phase 6 (#58, CE FICHIER) : finitions. Raccourci bureau natif
;                              (CreateShortcut, cible 2-Lancer_AlChess.bat),
;                              implementation reelle de LaunchAlChess (bouton
;                              "Lancer AlChess" de la page Finish), message de
;                              fin. Le code des 6 phases est desormais COMPLET.
;                              => VALIDATION VM WINDOWS RESTE A FAIRE (aucune
;                                 phase n'a jamais tourne sur un vrai Windows).
;  Phase 7 (#88, #89, #90) : Section "Synchronisation Git" (SecGit), executee
;                  en tete du SectionGroup. Detecte/installe git, puis fetch
;                  des tags + checkout du dernier tag de release (pas master,
;                  pour la securite — issue #90, suite #89) sur $EXEDIR — voir
;                  fonctions EnsureGitInstalled / GetLatestTag / SyncGitRepo.
;                  ADAPTATION : la demande #88 visait $INSTDIR et un
;                  remplacement de ZIP ; ce fichier n'a ni l'un ni l'autre
;                  (architecture $EXEDIR co-localise, cf. phase 1 ci-dessus),
;                  donc SyncGitRepo convertit le dossier en depot git plutot
;                  que d'y faire un "git clone" — non teste sur Windows.
;  Phase 9 (#563, SEC-022) : Stockfish et le runtime Visual C++ etaient
;                  telecharges puis executes sans aucune verification, et
;                  "releases/latest" pointait sur une version qui change sans
;                  prevenir (empreinte impossible a figer). Desormais :
;                  - Stockfish : version FIGEE (SF_VERSION/SF_ASSET/SF_URL/
;                    SF_SHA256 ci-dessous, memes valeurs que install_alchess.ps1,
;                    verifie sans reseau par
;                    nicsoft/tests/test_issue563_stockfish_pin.py) ; empreinte
;                    SHA-256 verifiee (VerifyFileSha256, via certutil, deja
;                    present sur Windows) AVANT toute extraction — en cas
;                    d'ecart, rien n'est extrait ni execute, le fichier est
;                    supprime, et l'installeur l'affiche clairement.
;                    ADAPTATION ASSUMEE : jusqu'a sf_18, Stockfish publiait 3
;                    binaires Windows x86-64 par variante CPU (avx2/
;                    sse41-popcnt/base) — d'ou la cascade TestAvx2Support/
;                    try_avx2/try_sse41/try_base qui existait ici. Depuis
;                    sf_19 (version figee ici), un seul binaire "universal"
;                    gere le choix du jeu d'instructions au demarrage : la
;                    cascade est donc retiree (plus qu'un seul fichier a
;                    verifier/telecharger) ; TryStockfishVariant garde un test
;                    d'execution reel en filet de securite.
;                  - Visual C++ : meme adresse "derniere version" qu'avant
;                    (conservee, demande explicite de l'issue), mais signature
;                    Authenticode verifiee (VerifyVCRedistSignature, via un
;                    court script PowerShell temporaire appelant
;                    Get-AuthenticodeSignature — cmdlet natif, aucun plugin
;                    NSIS installe) AVANT toute execution : doit etre valide
;                    ET emise par Microsoft, sinon meme regle (rien execute,
;                    fichier supprime, message clair).
;                  - Dans les deux cas, une verification qui ne PEUT PAS se
;                    faire (certutil/powershell indisponible, fichier illisible)
;                    est traitee comme un echec, jamais comme une reussite
;                    implicite.
;
;  --- AVERTISSEMENT PHASE 3 --------------------------------------------------
;  Cette section SecPython a ete validee uniquement par COMPILATION (makensis
;  sous Linux). Elle n'a JAMAIS ete executee sur un vrai Windows. Le portage
;  de la logique regex du .ps1 vers du decoupage de chaines NSIS est sujet a
;  erreurs : la syntaxe StrStr, FileReadLine, FindFirst/FindNext a ete suivie
;  selon la doc NSIS officielle, mais des bugs de runtime sont tres probables.
;  Les hypotheses non certaines :
;  - FileReadLine renvoie une ligne vide ("") en fin de fichier (pas d'erreur).
;  - nsExec::ExecToStack avec redirection cmd /c fonctionne comme attendu.
;  - Les chemins $LOCALAPPDATA, $PROGRAMFILES, $PROGRAMFILES64 sont fiables.
;  La validation VM sera plus longue que d'habitude pour cette phase.
;
;  Compilation : makensis installer-exe/alchess_setup.nsi
;  Voir GitHub issue #50 pour le contexte global et les phases suivantes.
; ============================================================================

Unicode true

!include "MUI2.nsh"
!include "WinVer.nsh"
!include "LogicLib.nsh"
!include "WordFunc.nsh"
!include "FileFunc.nsh"
!include "StrFunc.nsh"

; Declaration StrStr (issue #181) : recherche de sous-chaine, utilisee pour
; detecter les suffixes de pre-release ("a", "b", "rc") dans une version
; Python complete. Doit etre invoquee une fois hors de toute fonction.
${StrStr}

; ---------------------------------------------------------------------------
;  Variables globales
; ---------------------------------------------------------------------------
Var PythonExe        ; Chemin vers python.exe detecte, ou vide si rien trouve
Var TempLine         ; Ligne temporaire pour lecture de fichier
Var TempVersion      ; Version extraite (ex: "3.12")
Var TempFullVersion  ; Version complete extraite (ex: "3.15.0rc1") — issue #181
Var TempPath         ; Chemin extrait
Var TempMajor        ; Partie majeure de la version (ex: 3)
Var TempMinor        ; Partie mineure de la version (ex: 12)
Var VersionOK        ; 1 si version >= 3.12, 0 sinon

; Variables pour la section Stockfish (phase 4)
Var StockfishOK      ; 1 si Stockfish a ete installe et confirme fonctionnel

; Variables pour la section VCRedist (phase 5)
Var VCRedistOK       ; 1 si VC++ installe avec succes, 0 sinon

; Variable pour les points de controle horodates (diagnostic #64, suite #62)
Var LogMsg           ; Message a ecrire dans alchess_install_debug.log

; Variable pour la synchronisation Git sur tag de release (issue #90, suite #89)
Var LatestTag        ; Dernier tag de version trouve (ex: "v1.3.0"), "" si aucun

; ---------------------------------------------------------------------------
;  Variables de chemin — equivalents des chemins de install_alchess.ps1.
;  Toutes les references sont relatives a $EXEDIR (dossier du .exe execute),
;  jamais figees a la compilation. NSIS resout $EXEDIR au runtime, donc le
;  binaire "suit" le dossier ou il se trouve, comme $scriptDir cote .ps1.
;
;    NSIS                         PowerShell (install_alchess.ps1)
;    ---------------------------  ------------------------------------------
;    $EXEDIR                      $scriptDir  (Split-Path du .ps1)
;    $EXEDIR\engines             $ENGINES_DIR = "$scriptDir\engines"
;    $EXEDIR\venv                $venvPath    = "$scriptDir\venv"
;
;  Note : $EXEDIR n'est pas assignable ; on definit des !define pour les
;  sous-chemins afin de garder un point unique a maintenir dans les phases 3-5.
; ---------------------------------------------------------------------------
!define ENGINES_SUBDIR "engines"     ; ~ $ENGINES_DIR (relatif a $EXEDIR)
!define VENV_SUBDIR    "venv"        ; ~ $venvPath    (relatif a $EXEDIR)
!define MIN_PYTHON_MAJOR 3
!define MIN_PYTHON_MINOR 12

; ---------------------------------------------------------------------------
; Stockfish — version FIGEE (issue #563, SEC-022). Memes valeurs que les
; constantes $STOCKFISH_* de install_alchess.ps1 — verifie sans reseau par
; nicsoft/tests/test_issue563_stockfish_pin.py.
;
; COMMENT CHANGER DE VERSION DE STOCKFISH (les DEUX installeurs : ce fichier
; ET install_alchess.ps1, memes valeurs dans les deux) :
;   1. Relever le tag de la derniere release STABLE (jamais une pre-release/
;      RC) sur https://github.com/official-stockfish/Stockfish/releases.
;   2. Verifier sous quel(s) nom(s) l'asset Windows x86-64 est publie pour
;      CETTE version (API : /repos/official-stockfish/Stockfish/releases/tags/<tag>).
;      Jusqu'a sf_18, Stockfish publiait 3 variantes CPU (avx2/sse41-popcnt/
;      base) ; depuis sf_19, un seul binaire "universal". Si une future
;      version republie plusieurs fichiers Windows, il faudra restaurer une
;      boucle de telechargement par variante ici ET dans install_alchess.ps1
;      (voir l'ancienne cascade TestAvx2Support/try_avx2/try_sse41/try_base
;      dans l'historique git de ce fichier) — pas seulement changer ces
;      constantes.
;   3. Telecharger CHAQUE fichier Windows concerne dans un dossier temporaire
;      (jamais executer), calculer son empreinte SHA-256 (certutil -hashfile
;      <fichier> SHA256, ou PowerShell Get-FileHash), la comparer a celle
;      publiee par GitHub si elle existe (champ "digest" de l'API ci-dessus).
;   4. Reporter tag/nom/empreinte ICI ET dans install_alchess.ps1.
; ---------------------------------------------------------------------------
!define SF_VERSION "sf_19"
!define SF_ASSET   "stockfish-windows-x86-64-universal.zip"
!define SF_URL     "https://github.com/official-stockfish/Stockfish/releases/download/${SF_VERSION}/${SF_ASSET}"
!define SF_SHA256  "3c8bf1f9ea66a09350a40df4f632288285ac206d99f33ab5842c408fc30b48a7"

; URL Visual C++ Runtime (phase 5, issue #57)
; Meme URL que $VCREDIST_URL dans install_alchess.ps1
!define VCREDIST_URL "https://aka.ms/vs/17/release/vc_redist.x64.exe"

; Code de sortie "illegal instruction" (CPU incompatible) :
; 0xC000001D = -1073741795 en decimal signe
!define EXIT_ILLEGAL_INSTRUCTION -1073741795

; ---------------------------------------------------------------------------
;  Branding — coherent avec Write-Header de install_alchess.ps1
;  ("AlChess - Windows Installer").
; ---------------------------------------------------------------------------
Name "AlChess - Windows Installer"
BrandingText "AlChess - Windows Installer"
OutFile "AlChess_Setup.exe"

; Phase 8 (issue #113) : installeur standalone, dossier fixe et permanent.
; L'app est copiee depuis $EXEDIR (dossier de lancement du .exe, potentiellement
; temporaire — Telechargements, ZIP extrait, etc.) vers $INSTDIR, qui pointe
; TOUJOURS sur %LOCALAPPDATA%\AlChess. Le raccourci bureau reste donc valide
; meme si l'utilisateur deplace ou supprime le dossier d'ou il a lance le .exe.
; RequestExecutionLevel user : aucune ecriture hors du profil utilisateur.
; (Les phases 3-5 pourront relever le niveau si l'install de Python/VC++ le
;  necessite ; a evaluer le moment venu.)
RequestExecutionLevel user
InstallDir "$LOCALAPPDATA\AlChess"
ShowInstDetails show

; ---------------------------------------------------------------------------
;  Finish page : case a cocher "Lancer AlChess". Active (phase 6, #58) : la
;  fonction LaunchAlChess lance le lanceur co-localise 2-Lancer_AlChess.bat
;  depuis $EXEDIR via Exec.
; ---------------------------------------------------------------------------
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "Lancer AlChess"
!define MUI_FINISHPAGE_RUN_FUNCTION LaunchAlChess

; ---------------------------------------------------------------------------
;  Pages de l'assistant (interface moderne MUI2).
;  Welcome  : accueil / branding.
;  InstFiles: barre de progression (accueillera telechargements + install
;             de Python/Stockfish/VC++ dans les phases 3-5).
;  Finish   : fin + option "Lancer AlChess".
; ---------------------------------------------------------------------------
!define MUI_WELCOMEPAGE_TITLE "AlChess - Windows Installer"
!define MUI_WELCOMEPAGE_TEXT "Cet assistant configure AlChess sur votre PC (Windows 10 ou superieur).$\r$\n$\r$\nIl verifie Python 3.12, prepare l'environnement, et propose de telecharger le moteur d'echecs Stockfish ainsi que le runtime Visual C++ necessaire a Maia.$\r$\n$\r$\nAlChess sera configure directement dans ce dossier."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

; ---------------------------------------------------------------------------
;  Langue : francais (coherent avec le projet).
;  i18n futur possible : ajouter d'autres !insertmacro MUI_LANGUAGE ici (ex.
;  "English") + un bloc de selection de langue. Non urgent — le projet cible
;  un public francophone pour l'instant.
; ---------------------------------------------------------------------------
!insertmacro MUI_LANGUAGE "French"

; ---------------------------------------------------------------------------
;  Verification de la version de Windows au lancement (Windows 10+).
;  Equivalent de Assert-Windows10 dans le .ps1.
; ---------------------------------------------------------------------------
Function .onInit
    ${IfNot} ${AtLeastWin10}
        MessageBox MB_OK|MB_ICONSTOP "AlChess requiert Windows 10 ou superieur."
        Abort
    ${EndIf}
FunctionEnd

; ---------------------------------------------------------------------------
;  LaunchAlChess (phase 6, issue #58)
;  Cible du bouton "Lancer AlChess" de la page Finish. Lance le lanceur
;  co-localise 2-Lancer_AlChess.bat depuis $EXEDIR — JAMAIS le .ps1
;  directement (le .bat encapsule l'appel PowerShell avec -ExecutionPolicy
;  Bypass, exactement comme le raccourci bureau, cf. install_alchess.ps1).
;
;  Exec (et non ExecWait) : l'installeur se ferme juste apres cette page,
;  inutile d'attendre le retour de l'app — le serveur AlChess reste ouvert
;  en continu (le .bat n'a volontairement pas de "pause" final).
; ---------------------------------------------------------------------------
Function LaunchAlChess
    Exec '"$INSTDIR\2-Lancer_AlChess.bat"'
FunctionEnd

; ============================================================================
;  POINTS DE CONTROLE HORODATES — DIAGNOSTIC DISPARITION DU VENV (#64, suite #62)
; ============================================================================
;  Le diagnostic #62 n'a trouve AUCUNE cause dans notre code a la disparition
;  du venv apres une creation reussie. Plutot que d'attendre Process Monitor sur
;  la VM, on ecrit des points de controle horodates DURABLES (dans un fichier
;  log persistant, pas des DetailPrint qui disparaissent si la fenetre se ferme)
;  a plusieurs etapes cles du flux d'installation. Chaque ligne permet de borner
;  precisement le moment ou le venv disparait (ou de confirmer qu'il ne
;  disparait jamais et que le probleme est ailleurs, ex. au lancement de l'app).
;
;  Le fichier vit dans $EXEDIR\alchess_install_debug.log (PAS $TEMP) afin
;  qu'Alain puisse le consulter facilement apres coup, meme si l'installeur a
;  plante ou a ete ferme. Il n'est JAMAIS supprime automatiquement — retrait
;  manuel une fois le diagnostic termine.
; ---------------------------------------------------------------------------

; ---------------------------------------------------------------------------
;  LogCheckpoint
;  Ecrit un horodatage systeme fiable (%date% %time%, fournis par cmd) suivi
;  du contenu de $LogMsg dans le fichier log persistant. On preserve $0 (seul
;  registre utilise en interne) pour ne rien casser cote appelant.
; ---------------------------------------------------------------------------
Function LogCheckpoint
    Push $0
    nsExec::ExecToLog 'cmd /c echo %date% %time% - $LogMsg >> "$INSTDIR\alchess_install_debug.log"'
    Pop $0   ; code de sortie nsExec (ignore)
    Pop $0   ; restaure la valeur d'origine de $0
FunctionEnd

; ---------------------------------------------------------------------------
;  LogVenvState
;  Verifie la presence de venv\Scripts\python.exe et journalise l'etat en
;  ajoutant " : PRESENT" ou " : ABSENT" au prefixe passe dans $LogMsg.
;  Aucun registre utilise (au-dela de ceux preserves par LogCheckpoint).
; ---------------------------------------------------------------------------
Function LogVenvState
    IfFileExists "$INSTDIR\${VENV_SUBDIR}\Scripts\python.exe" lvs_present lvs_absent
    lvs_present:
        StrCpy $LogMsg "$LogMsg : PRESENT"
        Goto lvs_log
    lvs_absent:
        StrCpy $LogMsg "$LogMsg : ABSENT"
    lvs_log:
        Call LogCheckpoint
FunctionEnd

; ============================================================================
;  FONCTIONS UTILITAIRES POUR LA DETECTION PYTHON
; ============================================================================

; ---------------------------------------------------------------------------
;  ExtractVersionFromLine
;  Extrait une version X.Y d'une ligne contenant "-V:X.Y" (format py -0p).
;  Entree : ligne dans $TempLine
;  Sortie : version dans $TempVersion (ou vide si non trouvee)
;           chemin dans $TempPath (ou vide si non trouve)
;
;  Format attendu : "-V:3.12 *  C:\path\to\python.exe" ou sans le *
;  Le * optionnel indique la version par defaut du lanceur.
; ---------------------------------------------------------------------------
Function ExtractVersionFromLine
    StrCpy $TempVersion ""
    StrCpy $TempPath ""

    ; Chercher "-V:" dans la ligne
    StrCpy $R0 $TempLine
    StrCpy $R1 0  ; position de depart

    ; Recherche manuelle de "-V:" dans la chaine
    StrLen $R2 $R0
    ${If} $R2 == 0
        Return
    ${EndIf}

    ; Parcourir la chaine pour trouver "-V:"
    StrCpy $R3 0  ; index courant
    find_vcolon_loop:
        IntCmp $R3 $R2 not_found 0 not_found
        StrCpy $R4 $R0 3 $R3  ; extraire 3 caracteres a partir de $R3
        StrCmp $R4 "-V:" found_vcolon 0
        IntOp $R3 $R3 + 1
        Goto find_vcolon_loop

    not_found:
        Return

    found_vcolon:
        ; $R3 = position de "-V:"
        ; Extraire la version apres "-V:"
        IntOp $R5 $R3 + 3  ; position apres "-V:"

        ; Extraire jusqu'a l'espace, la fin de ligne, ou tout caractere qui
        ; n'est ni un chiffre ni un point (issue #54, correctif secondaire).
        ; Evite d'absorber un suffixe d'architecture colle sans espace, ex.
        ; "-V:3.12-32" (install 32-bit) ne doit donner que "3.12", pas "3.12-32".
        StrCpy $R6 ""  ; accumulateur de version
        extract_version_loop:
            StrCpy $R7 $R0 1 $R5  ; caractere courant
            StrCmp $R7 "" version_done 0
            ; whitelist : n'accepter qu'un chiffre ou un point, sinon on s'arrete
            StrCmp $R7 "." keep_ver_char 0
            StrCmp $R7 "0" keep_ver_char 0
            StrCmp $R7 "1" keep_ver_char 0
            StrCmp $R7 "2" keep_ver_char 0
            StrCmp $R7 "3" keep_ver_char 0
            StrCmp $R7 "4" keep_ver_char 0
            StrCmp $R7 "5" keep_ver_char 0
            StrCmp $R7 "6" keep_ver_char 0
            StrCmp $R7 "7" keep_ver_char 0
            StrCmp $R7 "8" keep_ver_char 0
            StrCmp $R7 "9" keep_ver_char 0
            Goto version_done
            keep_ver_char:
                StrCpy $R6 "$R6$R7"
                IntOp $R5 $R5 + 1
                Goto extract_version_loop

        version_done:
            StrCpy $TempVersion $R6

            ; L'extraction de version a pu s'arreter sur un suffixe d'archi
            ; colle (ex. "-32" dans "-V:3.12-32"). Sauter ce reste de token
            ; jusqu'au prochain espace (ou fin de ligne) avant de chercher le
            ; chemin, sinon le "-32" serait pris pour le debut du chemin.
            skip_arch_suffix:
                StrCpy $R7 $R0 1 $R5
                StrCmp $R7 "" path_not_found 0
                StrCmp $R7 " " skip_spaces_and_star 0
                IntOp $R5 $R5 + 1
                Goto skip_arch_suffix

            ; Maintenant chercher le chemin (apres le * optionnel)
            ; Sauter les espaces et le * eventuel
            skip_spaces_and_star:
                StrCpy $R7 $R0 1 $R5
                StrCmp $R7 "" path_not_found 0
                StrCmp $R7 " " skip_char 0
                StrCmp $R7 "*" skip_char 0
                Goto start_extract_path
                skip_char:
                    IntOp $R5 $R5 + 1
                    Goto skip_spaces_and_star

            start_extract_path:
                ; Le reste de la ligne est le chemin
                StrCpy $TempPath $R0 "" $R5
                ; Nettoyer les espaces en fin de chemin (trim)
                StrLen $R8 $TempPath
                ${If} $R8 > 0
                    IntOp $R8 $R8 - 1
                    trim_loop:
                        IntCmp $R8 0 trim_done 0 trim_done
                        StrCpy $R9 $TempPath 1 $R8
                        StrCmp $R9 " " do_trim 0
                        StrCmp $R9 "$\r" do_trim 0
                        StrCmp $R9 "$\n" do_trim 0
                        Goto trim_done
                        do_trim:
                            StrCpy $TempPath $TempPath $R8
                            IntOp $R8 $R8 - 1
                            Goto trim_loop
                ${EndIf}
                trim_done:
                Return

            path_not_found:
                StrCpy $TempPath ""
                Return
FunctionEnd

; ---------------------------------------------------------------------------
;  ExtractVersionFromPythonOutput
;  Extrait la version X.Y d'une sortie "Python X.Y.Z".
;  Entree : sortie dans $TempLine
;  Sortie : version dans $TempVersion (ou vide si non trouvee)
; ---------------------------------------------------------------------------
Function ExtractVersionFromPythonOutput
    StrCpy $TempVersion ""

    ; Chercher "Python " dans la ligne
    StrCpy $R0 $TempLine
    StrLen $R2 $R0

    ${If} $R2 < 10
        Return
    ${EndIf}

    ; Chercher "Python "
    StrCpy $R3 0
    find_python_loop:
        IntCmp $R3 $R2 not_found_py 0 not_found_py
        StrCpy $R4 $R0 7 $R3  ; "Python "
        StrCmp $R4 "Python " found_python 0
        IntOp $R3 $R3 + 1
        Goto find_python_loop

    not_found_py:
        Return

    found_python:
        ; Extraire la version apres "Python "
        IntOp $R5 $R3 + 7

        ; Extraire X.Y (premier et deuxieme segment seulement)
        StrCpy $R6 ""  ; accumulateur
        StrCpy $R7 0   ; compteur de points
        extract_py_ver_loop:
            StrCpy $R8 $R0 1 $R5
            StrCmp $R8 "" py_ver_done 0
            StrCmp $R8 " " py_ver_done 0
            StrCmp $R8 "$\r" py_ver_done 0
            StrCmp $R8 "$\n" py_ver_done 0
            ; Si c'est un point, incrementer le compteur
            StrCmp $R8 "." check_dots 0
            ; Sinon, ajouter le caractere
            StrCpy $R6 "$R6$R8"
            IntOp $R5 $R5 + 1
            Goto extract_py_ver_loop

            check_dots:
                IntOp $R7 $R7 + 1
                ; Si on a deja 1 point, on s'arrete (on veut X.Y, pas X.Y.Z).
                ; IntCmp val1 val2 <egal> <inferieur> <superieur> : au 1er point
                ; (R7==1) on ajoute le point et on continue ; au 2e point et
                ; au-dela (R7>1) on s'arrete. Le cas <superieur> DOIT donc
                ; pointer sur py_ver_done, sinon "3.9.7" donne "3.9.7" (bug #54)
                ; puis un minor gonfle ("97") qui accepte a tort une version < 3.12.
                IntCmp $R7 1 add_dot py_ver_done py_ver_done
                add_dot:
                    StrCpy $R6 "$R6."
                    IntOp $R5 $R5 + 1
                    Goto extract_py_ver_loop

        py_ver_done:
            StrCpy $TempVersion $R6
            Return
FunctionEnd

; ---------------------------------------------------------------------------
;  ExtractFullVersionFromPythonOutput (issue #181)
;  Extrait la version COMPLETE (ex: "3.15.0rc1") d'une sortie "Python X.Y.Z...".
;  Contrairement a ExtractVersionFromPythonOutput ci-dessus (qui tronque
;  volontairement a "X.Y" pour la comparaison au minimum requis), celle-ci
;  garde tout le suffixe (a/b/rc) : necessaire pour detecter une pre-release,
;  que le X.Y seul ne revele pas (ex. "3.15" >= 3.12 semble OK alors que
;  "3.15.0rc1" ne l'est pas — pas de wheel precompile pour une RC).
;  Entree : sortie dans $TempLine
;  Sortie : version complete dans $TempFullVersion (ou vide si non trouvee)
; ---------------------------------------------------------------------------
Function ExtractFullVersionFromPythonOutput
    StrCpy $TempFullVersion ""

    StrCpy $R0 $TempLine
    StrLen $R2 $R0

    ${If} $R2 < 8
        Return
    ${EndIf}

    StrCpy $R3 0
    find_python_full_loop:
        IntCmp $R3 $R2 not_found_py_full 0 not_found_py_full
        StrCpy $R4 $R0 7 $R3  ; "Python "
        StrCmp $R4 "Python " found_python_full 0
        IntOp $R3 $R3 + 1
        Goto find_python_full_loop

    not_found_py_full:
        Return

    found_python_full:
        IntOp $R5 $R3 + 7
        StrCpy $R6 ""
        extract_full_ver_loop:
            StrCpy $R7 $R0 1 $R5
            StrCmp $R7 "" full_ver_done 0
            StrCmp $R7 " " full_ver_done 0
            StrCmp $R7 "$\r" full_ver_done 0
            StrCmp $R7 "$\n" full_ver_done 0
            StrCpy $R6 "$R6$R7"
            IntOp $R5 $R5 + 1
            Goto extract_full_ver_loop
        full_ver_done:
            StrCpy $TempFullVersion $R6
            Return
FunctionEnd

; ---------------------------------------------------------------------------
;  CompareVersionToMinimum
;  Compare $TempVersion (format "X.Y") au minimum requis (3.12).
;  Sortie : $VersionOK = 1 si >= 3.12, 0 sinon
; ---------------------------------------------------------------------------
Function CompareVersionToMinimum
    StrCpy $VersionOK 0
    StrCpy $TempMajor ""
    StrCpy $TempMinor ""

    ; Extraire major et minor de $TempVersion
    StrCpy $R0 $TempVersion
    StrLen $R1 $R0

    ${If} $R1 == 0
        Return
    ${EndIf}

    ; Trouver le point
    StrCpy $R2 0  ; index
    find_dot_loop:
        IntCmp $R2 $R1 no_dot 0 no_dot
        StrCpy $R3 $R0 1 $R2
        StrCmp $R3 "." found_dot 0
        IntOp $R2 $R2 + 1
        Goto find_dot_loop

    no_dot:
        Return

    found_dot:
        ; $R2 = position du point
        StrCpy $TempMajor $R0 $R2        ; partie avant le point
        IntOp $R4 $R2 + 1
        StrCpy $TempMinor $R0 "" $R4     ; partie apres le point

        ; Nettoyer TempMinor (peut avoir des caracteres parasites)
        StrCpy $R5 ""
        StrCpy $R6 0
        clean_minor_loop:
            StrCpy $R7 $TempMinor 1 $R6
            StrCmp $R7 "" clean_minor_done 0
            ; Garder seulement les chiffres
            StrCmp $R7 "0" add_digit 0
            StrCmp $R7 "1" add_digit 0
            StrCmp $R7 "2" add_digit 0
            StrCmp $R7 "3" add_digit 0
            StrCmp $R7 "4" add_digit 0
            StrCmp $R7 "5" add_digit 0
            StrCmp $R7 "6" add_digit 0
            StrCmp $R7 "7" add_digit 0
            StrCmp $R7 "8" add_digit 0
            StrCmp $R7 "9" add_digit 0
            Goto clean_minor_done
            add_digit:
                StrCpy $R5 "$R5$R7"
                IntOp $R6 $R6 + 1
                Goto clean_minor_loop
        clean_minor_done:
            StrCpy $TempMinor $R5

        ; Comparer major > MIN_PYTHON_MAJOR ?
        IntCmp $TempMajor ${MIN_PYTHON_MAJOR} check_minor version_too_old version_ok

        check_minor:
            ; major == MIN_PYTHON_MAJOR, comparer minor
            IntCmp $TempMinor ${MIN_PYTHON_MINOR} version_ok version_too_old version_ok

        version_too_old:
            StrCpy $VersionOK 0
            Return

        version_ok:
            StrCpy $VersionOK 1
            Return
FunctionEnd

; ---------------------------------------------------------------------------
;  CheckPythonVersionWarning (issue #181, suite essai2)
;  Avertit — SANS bloquer — si le Python detecte est une pre-release
;  (alpha/beta/rc, ex. "3.15.0rc1") ou une version ancienne (< 3.10). Ces deux
;  cas produisent des erreurs pip peu claires plutot qu'un message explicite
;  (constate avec Python 3.15rc1 : hidapi ne compile pas faute de MSVC, car
;  aucun wheel precompile n'existe pour une RC).
;
;  POURQUOI CE GARDE-FOU EST NECESSAIRE EN PLUS DE LA DETECTION EXISTANTE :
;  TryPy0p / TryPythonInPath / TryScanStandardDirs (phase 3, #53/#54) et
;  CompareVersionToMinimum ne comparent que "X.Y" au minimum requis
;  (${MIN_PYTHON_MAJOR}.${MIN_PYTHON_MINOR} = 3.12). Une pre-release comme
;  "3.15.0rc1" est tronquee a "3.15" par ExtractVersionFromPythonOutput, et
;  3.15 >= 3.12 est accepte sans jamais regarder le suffixe "rc1" : c'est
;  exactement le cas signale par l'issue. D'ou cette verification
;  complementaire, basee sur ExtractFullVersionFromPythonOutput (qui garde le
;  suffixe), appelee juste apres une detection reussie (SecPython, label
;  found_python), AVANT la creation du venv (SecVenv).
;
;  Pas un blocage dur : MessageBox MB_OKCANCEL laisse l'utilisateur decider.
;  IDCANCEL => Abort propre (annule l'installation, comme les autres echecs
;  bloquants du fichier) ; IDOK => on poursuit normalement.
;
;  Entree : $PythonExe (deja detecte par une des 3 strategies)
; ---------------------------------------------------------------------------
Function CheckPythonVersionWarning
    nsExec::ExecToStack '"$PythonExe" --version 2>&1'
    Pop $R0        ; code de sortie
    Pop $TempLine  ; sortie "Python X.Y.Z..."
    IntCmp $R0 0 cpvw_check cpvw_done cpvw_done

    cpvw_check:
        Call ExtractFullVersionFromPythonOutput
        StrCmp $TempFullVersion "" cpvw_done 0

        Call ExtractVersionFromPythonOutput   ; renseigne $TempVersion = "X.Y"
        StrCmp $TempVersion "" cpvw_done 0

        ; -- Pre-release : sous-chaine "rc", "a" ou "b" dans la version complete --
        ; Une version stable n'est composee que de chiffres et de points ; ces
        ; lettres n'apparaissent que dans un suffixe de pre-release CPython
        ; (ex. "3.13.0a1", "3.13.0b2", "3.13.0rc1"), la recherche de
        ; sous-chaine brute suffit donc, sans regex.
        ${StrStr} $R1 $TempFullVersion "rc"
        StrCmp $R1 "" 0 cpvw_prerelease
        ${StrStr} $R1 $TempFullVersion "a"
        StrCmp $R1 "" 0 cpvw_prerelease
        ${StrStr} $R1 $TempFullVersion "b"
        StrCmp $R1 "" cpvw_check_old cpvw_prerelease

    cpvw_check_old:
        ; -- Version ancienne (< 3.10) : reutilise le decoupage major/minor de
        ;    CompareVersionToMinimum (effet de bord sur $TempMajor/$TempMinor),
        ;    mais avec NOTRE propre seuil (3.10), pas le sien (3.12). --
        Call CompareVersionToMinimum
        StrCmp $TempMajor "" cpvw_done 0
        IntCmp $TempMajor 3 cpvw_check_minor_old cpvw_old cpvw_done
        cpvw_check_minor_old:
            IntCmp $TempMinor 10 cpvw_done cpvw_old cpvw_done
        cpvw_old:
            MessageBox MB_OKCANCEL|MB_ICONEXCLAMATION "Version de Python detectee : $TempFullVersion$\r$\n$\r$\nCette version est ancienne et peut provoquer des erreurs lors de l'installation des dependances (pip, compilation de paquets natifs).$\r$\n$\r$\nIl est recommande d'installer Python 3.12 ou 3.13 (version stable) depuis :$\r$\nhttps://www.python.org/downloads/$\r$\n$\r$\nContinuer quand meme avec $TempFullVersion ?" IDOK cpvw_done IDCANCEL cpvw_user_abort

    cpvw_prerelease:
        MessageBox MB_OKCANCEL|MB_ICONEXCLAMATION "Version de Python detectee : $TempFullVersion$\r$\n$\r$\nCeci est une version de pre-publication (alpha/beta/rc). Elle peut faire echouer l'installation des dependances : certains paquets (ex. hidapi) n'ont pas de version precompilee pour une pre-release et necessitent alors un compilateur (MSVC) absent du systeme.$\r$\n$\r$\nIl est recommande d'installer Python 3.12 ou 3.13 (version stable) depuis :$\r$\nhttps://www.python.org/downloads/$\r$\n$\r$\nContinuer quand meme avec $TempFullVersion ?" IDOK cpvw_done IDCANCEL cpvw_user_abort

    cpvw_user_abort:
        Abort

    cpvw_done:
        Return
FunctionEnd

; ---------------------------------------------------------------------------
;  TryPy0p
;  Strategie 1 : utiliser "py -0p" pour enumerer les versions Python
;  Sortie : $PythonExe contient le chemin si trouve, sinon vide
; ---------------------------------------------------------------------------
Function TryPy0p
    DetailPrint "Strategie 1 : recherche via py -0p (lanceur Windows)..."

    ; Executer py -0p et rediriger vers un fichier temporaire
    nsExec::ExecToStack 'cmd /c py -0p > "$TEMP\py0p.txt" 2>NUL'
    Pop $R0  ; exit code
    Pop $R1  ; output (vide car redirige)

    ; Si py n'existe pas, exit code != 0
    IntCmp $R0 0 py_found py_not_found py_not_found

    py_not_found:
        DetailPrint "  Lanceur py non disponible."
        Delete "$TEMP\py0p.txt"
        Return

    py_found:
        ; Ouvrir le fichier et parcourir les lignes
        FileOpen $R2 "$TEMP\py0p.txt" r
        ${If} $R2 == ""
            DetailPrint "  Impossible d'ouvrir le fichier temporaire."
            Return
        ${EndIf}

        read_line_loop:
            FileRead $R2 $TempLine
            StrCmp $TempLine "" end_of_file 0

            ; #67 (verification generale strategies 1/2) : ExtractVersionFromLine
            ; (utilise $R0-$R9) et CompareVersionToMinimum ecrasent $R2, qui est
            ; ICI le handle de fichier ouvert par FileOpen. Sans sauvegarde, la
            ; boucle de lecture ne lit plus qu'une seule ligne (FileRead sur un
            ; handle corrompu). On preserve le handle sur la pile.
            Push $R2
            ; Appeler la fonction d'extraction
            Call ExtractVersionFromLine

            ; Verifier si on a trouve une version
            StrCmp $TempVersion "" line_no_version 0

            ; Comparer la version
            Call CompareVersionToMinimum
            Pop $R2                       ; restaurer le handle avant de continuer
            IntCmp $VersionOK 1 check_path read_line_loop read_line_loop

            line_no_version:
                Pop $R2                   ; restaurer le handle (pile equilibree)
                Goto read_line_loop

            check_path:
                ; Verifier que le chemin existe
                StrCmp $TempPath "" read_line_loop 0
                IfFileExists $TempPath found_valid_python read_line_loop

            found_valid_python:
                DetailPrint "  Python $TempVersion detecte : $TempPath"
                StrCpy $PythonExe $TempPath
                ; -- DIAGNOSTIC #66 (suite #65) : tracer quelle strategie assigne $PythonExe --
                StrCpy $LogMsg "STRATEGIE 1 (py -0p) a assigne PythonExe = $PythonExe"
                Call LogCheckpoint
                FileClose $R2
                Delete "$TEMP\py0p.txt"
                Return

        end_of_file:
            FileClose $R2
            Delete "$TEMP\py0p.txt"
            DetailPrint "  Aucune version compatible trouvee via py -0p."
            Return
FunctionEnd

; ---------------------------------------------------------------------------
;  TryPythonInPath
;  Strategie 2 : tester "python --version" dans le PATH
;  Sortie : $PythonExe = "python" si trouve, sinon inchange
; ---------------------------------------------------------------------------
Function TryPythonInPath
    DetailPrint "Strategie 2 : recherche de python dans le PATH..."

    nsExec::ExecToStack 'cmd /c python --version 2>&1'
    Pop $R0  ; exit code
    Pop $TempLine  ; output "Python X.Y.Z"

    IntCmp $R0 0 python_in_path python_not_in_path python_not_in_path

    python_not_in_path:
        DetailPrint "  python non trouve dans le PATH."
        Return

    python_in_path:
        ; Extraire la version
        Call ExtractVersionFromPythonOutput
        StrCmp $TempVersion "" python_not_in_path 0

        ; Comparer
        Call CompareVersionToMinimum
        IntCmp $VersionOK 1 python_path_ok python_not_in_path python_not_in_path

        python_path_ok:
            DetailPrint "  Python $TempVersion detecte dans le PATH."
            StrCpy $PythonExe "python"
            ; -- DIAGNOSTIC #66 (suite #65) : tracer quelle strategie assigne $PythonExe --
            StrCpy $LogMsg "STRATEGIE 2 (PATH) a assigne PythonExe = $PythonExe"
            Call LogCheckpoint
            Return
FunctionEnd

; ---------------------------------------------------------------------------
;  TryScanStandardDirs
;  Strategie 3 : scanner les dossiers d'installation standards
;  Sortie : $PythonExe contient le chemin si trouve, sinon inchange
; ---------------------------------------------------------------------------
Function TryScanStandardDirs
    DetailPrint "Strategie 3 : scan des dossiers d'installation standards..."

    ; Liste des racines a scanner :
    ; 1. $LOCALAPPDATA\Programs\Python\Python3*
    ; 2. $PROGRAMFILES\Python3*
    ; 3. $PROGRAMFILES64\Python3*

    ; --- Racine 1 : LOCALAPPDATA ---
    StrCpy $R0 "$LOCALAPPDATA\Programs\Python"
    IfFileExists "$R0\*.*" scan_localappdata skip_localappdata

    scan_localappdata:
        DetailPrint "  Scan de $R0..."
        FindFirst $R1 $R2 "$R0\Python3*"
        ${If} $R1 != ""
            scan_localappdata_loop:
                StrCmp $R2 "" scan_localappdata_done 0
                StrCmp $R2 "." scan_localappdata_next 0
                StrCmp $R2 ".." scan_localappdata_next 0

                ; Verifier si c'est un dossier Python3xx valide
                StrCpy $R3 "$R0\$R2\python.exe"
                IfFileExists $R3 test_localappdata_python scan_localappdata_next

                test_localappdata_python:
                    ; #67 : TestPythonExe -> ExtractVersionFromPythonOutput /
                    ; CompareVersionToMinimum reutilisent $R0-$R3 (registres
                    ; globaux NSIS, aucune pile automatique entre fonctions).
                    ; Sans sauvegarde, $R3 (chemin complet) devient "." et $R0
                    ; (racine) / $R1 (handle FindFirst) sont ecrases : cela
                    ; corrompt $PythonExe (bug confirme #66) ET casse la boucle
                    ; de scan des la 2e version. Sauvegarde/restauration par pile.
                    Push $R0
                    Push $R1
                    Push $R2
                    Push $R3
                    Call TestPythonExe
                    Pop $R3
                    Pop $R2
                    Pop $R1
                    Pop $R0
                    IntCmp $VersionOK 1 found_in_localappdata scan_localappdata_next scan_localappdata_next

                found_in_localappdata:
                    DetailPrint "  Python $TempVersion detecte : $R3"
                    StrCpy $PythonExe $R3
                    ; -- DIAGNOSTIC #66 (suite #65) : tracer quelle strategie assigne $PythonExe --
                    StrCpy $LogMsg "STRATEGIE 3 (scan dossiers) a assigne PythonExe = $PythonExe"
                    Call LogCheckpoint
                    FindClose $R1
                    Return

                scan_localappdata_next:
                    FindNext $R1 $R2
                    Goto scan_localappdata_loop

            scan_localappdata_done:
                FindClose $R1
        ${EndIf}

    skip_localappdata:

    ; --- Racine 2 : PROGRAMFILES ---
    StrCpy $R0 "$PROGRAMFILES"
    IfFileExists "$R0\*.*" scan_programfiles skip_programfiles

    scan_programfiles:
        DetailPrint "  Scan de $R0..."
        FindFirst $R1 $R2 "$R0\Python3*"
        ${If} $R1 != ""
            scan_programfiles_loop:
                StrCmp $R2 "" scan_programfiles_done 0
                StrCmp $R2 "." scan_programfiles_next 0
                StrCmp $R2 ".." scan_programfiles_next 0

                StrCpy $R3 "$R0\$R2\python.exe"
                IfFileExists $R3 test_programfiles_python scan_programfiles_next

                test_programfiles_python:
                    ; #67 : meme correctif que pour LOCALAPPDATA (voir plus haut) —
                    ; preserver $R0-$R3 clobbers par la chaine TestPythonExe.
                    Push $R0
                    Push $R1
                    Push $R2
                    Push $R3
                    Call TestPythonExe
                    Pop $R3
                    Pop $R2
                    Pop $R1
                    Pop $R0
                    IntCmp $VersionOK 1 found_in_programfiles scan_programfiles_next scan_programfiles_next

                found_in_programfiles:
                    DetailPrint "  Python $TempVersion detecte : $R3"
                    StrCpy $PythonExe $R3
                    ; -- DIAGNOSTIC #66 (suite #65) : tracer quelle strategie assigne $PythonExe --
                    StrCpy $LogMsg "STRATEGIE 3 (scan dossiers) a assigne PythonExe = $PythonExe"
                    Call LogCheckpoint
                    FindClose $R1
                    Return

                scan_programfiles_next:
                    FindNext $R1 $R2
                    Goto scan_programfiles_loop

            scan_programfiles_done:
                FindClose $R1
        ${EndIf}

    skip_programfiles:

    ; --- Racine 3 : PROGRAMFILES64 (si different de PROGRAMFILES) ---
    StrCmp $PROGRAMFILES64 $PROGRAMFILES done_scanning 0
    StrCpy $R0 "$PROGRAMFILES64"
    IfFileExists "$R0\*.*" scan_programfiles64 done_scanning

    scan_programfiles64:
        DetailPrint "  Scan de $R0..."
        FindFirst $R1 $R2 "$R0\Python3*"
        ${If} $R1 != ""
            scan_programfiles64_loop:
                StrCmp $R2 "" scan_programfiles64_done 0
                StrCmp $R2 "." scan_programfiles64_next 0
                StrCmp $R2 ".." scan_programfiles64_next 0

                StrCpy $R3 "$R0\$R2\python.exe"
                IfFileExists $R3 test_programfiles64_python scan_programfiles64_next

                test_programfiles64_python:
                    ; #67 : meme correctif que pour LOCALAPPDATA (voir plus haut) —
                    ; preserver $R0-$R3 clobbers par la chaine TestPythonExe.
                    Push $R0
                    Push $R1
                    Push $R2
                    Push $R3
                    Call TestPythonExe
                    Pop $R3
                    Pop $R2
                    Pop $R1
                    Pop $R0
                    IntCmp $VersionOK 1 found_in_programfiles64 scan_programfiles64_next scan_programfiles64_next

                found_in_programfiles64:
                    DetailPrint "  Python $TempVersion detecte : $R3"
                    StrCpy $PythonExe $R3
                    ; -- DIAGNOSTIC #66 (suite #65) : tracer quelle strategie assigne $PythonExe --
                    StrCpy $LogMsg "STRATEGIE 3 (scan dossiers) a assigne PythonExe = $PythonExe"
                    Call LogCheckpoint
                    FindClose $R1
                    Return

                scan_programfiles64_next:
                    FindNext $R1 $R2
                    Goto scan_programfiles64_loop

            scan_programfiles64_done:
                FindClose $R1
        ${EndIf}

    done_scanning:
        DetailPrint "  Aucune version compatible trouvee dans les dossiers standards."
        Return
FunctionEnd

; ---------------------------------------------------------------------------
;  TestPythonExe
;  Teste un executable Python et verifie sa version.
;  Entree : $R3 = chemin vers python.exe
;  Sortie : $TempVersion = version, $VersionOK = 1 si >= 3.12
; ---------------------------------------------------------------------------
Function TestPythonExe
    StrCpy $VersionOK 0
    StrCpy $TempVersion ""

    ; Executer python --version
    nsExec::ExecToStack 'cmd /c "$R3" --version 2>&1'
    Pop $R4  ; exit code
    Pop $TempLine  ; output

    IntCmp $R4 0 extract_test_version test_failed test_failed

    test_failed:
        Return

    extract_test_version:
        Call ExtractVersionFromPythonOutput
        StrCmp $TempVersion "" test_failed 0
        Call CompareVersionToMinimum
        Return
FunctionEnd

; ---------------------------------------------------------------------------
;  InstallPython312NSIS (phase 3bis, issue #60)
;  Portage de Install-Python312 (install_alchess.ps1 ~l.130-164).
;  Appelee UNIQUEMENT quand les 3 strategies de detection de SecPython
;  (#53/#54) n'ont rien trouve. Installe Python 3.12 via winget, puis
;  reutilise TryScanStandardDirs (strategie 3, phase 3) pour confirmer la
;  detection.
;
;  POURQUOI RE-SCAN plutot que rafraichir le PATH : apres un winget install,
;  le PATH mis a jour n'est ecrit que dans le registre (HKLM/HKCU\Environment).
;  Le process NSIS a capture SON PATH au demarrage et ne le verra jamais
;  changer. Reconstruire le PATH a la main (concat registre Machine + User)
;  est fragile. TryScanStandardDirs scanne directement
;  %LOCALAPPDATA%\Programs\Python\Python3* (ou winget installe par defaut en
;  scope utilisateur, l'installeur tournant en RequestExecutionLevel user) :
;  il trouve Python fraichement installe sans dependre du PATH du tout.
;
;  ELEVATION UAC : contrairement a vc_redist.x64.exe (phase 5), winget en
;  scope utilisateur ne demande normalement PAS d'elevation. On utilise donc
;  nsExec (et non ExecShell comme pour le VC++ redist) : nsExec attend
;  reellement la fin du process et recupere son vrai code de sortie, sans
;  Sleep fixe a deviner. ExecToLog (plutot qu'ExecToStack) affiche en plus la
;  progression de winget en direct, utile car le telechargement de Python peut
;  prendre un moment. HYPOTHESE NON VERIFIEE (Linux) : si un test VM revele que
;  winget demande malgre tout une elevation, il faudra le documenter plutot que
;  de forcer un correctif non teste.
;
;  Cette fonction Abort proprement (message clair + lien manuel) dans les 3
;  cas d'echec : winget absent, install ratee, installe-mais-non-detecte.
;  En cas de succes, $PythonExe contient le chemin (renseigne par
;  TryScanStandardDirs) et la fonction Return normalement.
; ---------------------------------------------------------------------------
Function InstallPython312NSIS
    DetailPrint "================================================"
    DetailPrint "Installation automatique de Python 3.12 via winget"
    DetailPrint "================================================"

    ; 1. Verifier que winget est disponible. cmd /c garantit un lancement
    ;    (cmd.exe existe toujours) : si winget est absent, cmd renvoie un code
    ;    non-zero (9009 = commande introuvable), qu'on teste ci-dessous.
    DetailPrint "Verification de la disponibilite de winget..."
    nsExec::ExecToStack 'cmd /c winget --version'
    Pop $R0  ; code de sortie
    Pop $R1  ; sortie (version winget si present)
    IntCmp $R0 0 winget_ok winget_absent winget_absent

    winget_absent:
        DetailPrint "================================================"
        DetailPrint "ECHEC : winget n'est pas disponible sur ce systeme."
        DetailPrint "================================================"
        DetailPrint "Installez Python 3.12 manuellement depuis :"
        DetailPrint "  https://www.python.org/downloads/release/python-3120/"
        DetailPrint "Cochez 'Add Python to PATH' pendant l'installation,"
        DetailPrint "puis relancez cet installeur."
        MessageBox MB_OK|MB_ICONSTOP "winget n'est pas disponible sur ce systeme.$\r$\n$\r$\nInstallez Python 3.12 manuellement depuis :$\r$\nhttps://www.python.org/downloads/release/python-3120/$\r$\n$\r$\nCochez 'Add Python to PATH' pendant l'installation, puis relancez cet installeur."
        Abort

    winget_ok:
        DetailPrint "  winget disponible."

        ; 2. Installer Python 3.12 via winget. ExecToLog affiche la progression
        ;    en direct dans les details (telechargement potentiellement long).
        DetailPrint "Installation de Python 3.12 via winget (le telechargement peut prendre un moment)..."
        nsExec::ExecToLog 'cmd /c winget install Python.Python.3.12 --accept-package-agreements --accept-source-agreements'
        Pop $R0  ; code de sortie (ExecToLog ne pousse que le code, pas la sortie)
        IntCmp $R0 0 winget_install_ok winget_install_fail winget_install_fail

    winget_install_fail:
        DetailPrint "================================================"
        DetailPrint "ECHEC : l'installation de Python via winget a echoue (code $R0)."
        DetailPrint "================================================"
        DetailPrint "Installez Python 3.12 manuellement depuis :"
        DetailPrint "  https://www.python.org/downloads/release/python-3120/"
        DetailPrint "puis relancez cet installeur."
        MessageBox MB_OK|MB_ICONSTOP "L'installation de Python via winget a echoue (code $R0).$\r$\n$\r$\nInstallez Python 3.12 manuellement depuis :$\r$\nhttps://www.python.org/downloads/release/python-3120/$\r$\n$\r$\npuis relancez cet installeur."
        Abort

    winget_install_ok:
        DetailPrint "  Installation winget terminee."

        ; 3. Re-scan des dossiers standards (strategie 3, reutilisation directe).
        ;    Aveugle au PATH : trouve Python fraichement installe sans bidouiller
        ;    de variable d'environnement (cf. commentaire d'en-tete).
        DetailPrint "Verification de la detection de Python fraichement installe..."
        Call TryScanStandardDirs
        ; -- DIAGNOSTIC #66 (suite #65) : valeur de $PythonExe apres le re-scan post-winget --
        StrCpy $LogMsg "PHASE 3BIS (post-winget) re-scan a donne PythonExe = $PythonExe"
        Call LogCheckpoint
        StrCmp $PythonExe "" python_installed_not_detected python_install_success

    python_installed_not_detected:
        DetailPrint "================================================"
        DetailPrint "Python a ete installe mais n'est pas encore detecte."
        DetailPrint "================================================"
        DetailPrint "Redemarrez votre PC puis relancez cet installeur."
        MessageBox MB_OK|MB_ICONEXCLAMATION "Python 3.12 a ete installe mais n'est pas encore detecte par l'installeur.$\r$\n$\r$\nRedemarrez votre PC puis relancez cet installeur."
        Abort

    python_install_success:
        DetailPrint "  Python detecte apres installation : $PythonExe"
        Return
FunctionEnd

; ============================================================================
;  FONCTIONS UTILITAIRES POUR STOCKFISH (PHASE 4)
; ============================================================================

; ---------------------------------------------------------------------------
;  DownloadStockfish
;  Telecharge l'asset Stockfish (version figee, ${SF_VERSION}) via Inetc.
;  Entree : $R0 = URL
;  Sortie : $R2 = "OK" si succes, message d'erreur sinon
;           Fichier telecharge dans $TEMP\stockfish.zip
; ---------------------------------------------------------------------------
Function DownloadStockfish
    DetailPrint "Telechargement Stockfish (${SF_VERSION})..."
    DetailPrint "  Source : $R0"
    inetc::get /caption "Telechargement Stockfish (${SF_VERSION})" "$R0" "$TEMP\stockfish.zip" /end
    Pop $R2  ; "OK" ou message d'erreur
FunctionEnd

; ---------------------------------------------------------------------------
;  VerifyFileSha256 (issue #563, SEC-022)
;  Calcule l'empreinte SHA-256 d'un fichier via certutil (outil Windows
;  natif, present sur tout Windows 10/11 — aucun plugin NSIS supplementaire
;  a installer) et la compare a une empreinte de reference. StrCmp est
;  INSENSIBLE A LA CASSE dans NSIS (StrCmpS serait la variante sensible a la
;  casse) : la comparaison fonctionne donc quelle que soit la casse rendue
;  par certutil. La ligne 2 de sa sortie est TOUJOURS l'empreinte brute,
;  quelle que soit la langue de l'OS (seules les lignes 1 et 3, ignorees ici,
;  sont localisees) — meme patron FileOpen/FileRead que GetLatestTag
;  ci-dessus.
;  Entree : $R0 = chemin du fichier, $R1 = empreinte attendue
;  Sortie : $R2 = "OK" si l'empreinte correspond, "MISMATCH" si elle diverge,
;           "ERROR" si le controle lui-meme a echoue (fichier absent,
;           certutil indisponible...) — un doute est traite comme un echec
;           par l'appelant, jamais comme une reussite implicite.
; ---------------------------------------------------------------------------
Function VerifyFileSha256
    StrCpy $R2 "ERROR"
    Delete "$TEMP\alchess_hash.txt"
    nsExec::ExecToStack 'cmd /c certutil -hashfile "$R0" SHA256 > "$TEMP\alchess_hash.txt" 2>NUL'
    Pop $R3
    IntCmp $R3 0 vfs_cmd_ok vfs_done vfs_done

    vfs_cmd_ok:
        FileOpen $R4 "$TEMP\alchess_hash.txt" r
        ${If} $R4 == ""
            Goto vfs_done
        ${EndIf}
        FileRead $R4 $R5   ; ligne 1 : en-tete localise, ignoree
        FileRead $R4 $R5   ; ligne 2 : l'empreinte elle-meme
        FileClose $R4

        ; Retirer $\r / $\n de fin de ligne (meme boucle de trim que
        ; GetLatestTag ci-dessus).
        StrLen $R6 $R5
        ${If} $R6 > 0
            IntOp $R6 $R6 - 1
            vfs_trim_loop:
                IntCmp $R6 0 vfs_trim_done 0 vfs_trim_done
                StrCpy $R7 $R5 1 $R6
                StrCmp $R7 "$\r" vfs_do_trim 0
                StrCmp $R7 "$\n" vfs_do_trim 0
                Goto vfs_trim_done
                vfs_do_trim:
                    StrCpy $R5 $R5 $R6
                    IntOp $R6 $R6 - 1
                    Goto vfs_trim_loop
        ${EndIf}
        vfs_trim_done:

        StrCmp $R5 $R1 vfs_match vfs_mismatch

        vfs_match:
            StrCpy $R2 "OK"
            Goto vfs_done
        vfs_mismatch:
            StrCpy $R2 "MISMATCH"
            Goto vfs_done

    vfs_done:
        Delete "$TEMP\alchess_hash.txt"
        Return
FunctionEnd

; ---------------------------------------------------------------------------
;  VerifyVCRedistSignature (issue #563, SEC-022)
;  Verifie que le fichier $R0 porte une signature Authenticode valide emise
;  par Microsoft, AVANT toute execution. Ecrit un court script PowerShell
;  temporaire (Get-AuthenticodeSignature, cmdlet natif, aucune dependance
;  externe) plutot qu'une ligne de commande imbriquee dans cmd /c, pour
;  eviter l'echappement de guillemets sur trois niveaux (NSIS -> cmd ->
;  powershell -Command) — meme patron FileOpen/FileWrite/FileClose que
;  ProbeStockfish ci-dessus pour son fichier stdin temporaire.
;  Entree : $R0 = chemin du fichier a verifier
;  Sortie : $R9 = "VALID" si signature Authenticode valide ET editeur
;           Microsoft, "INVALID" sinon — y compris si le controle lui-meme
;           ne peut pas se faire (powershell indisponible, script illisible,
;           etc.) : traite comme un echec, jamais comme une reussite
;           implicite.
; ---------------------------------------------------------------------------
Function VerifyVCRedistSignature
    StrCpy $R9 "INVALID"

    FileOpen $R4 "$TEMP\alchess_verify_sig.ps1" w
    ${If} $R4 == ""
        Return
    ${EndIf}
    FileWrite $R4 '$$sig = Get-AuthenticodeSignature -LiteralPath "$R0"$\r$\n'
    FileWrite $R4 'if ($$sig.Status -eq "Valid" -and $$sig.SignerCertificate -and $$sig.SignerCertificate.Subject -match "Microsoft Corporation") { Write-Output "VALID" } else { Write-Output "INVALID" }$\r$\n'
    FileClose $R4

    Delete "$TEMP\alchess_sigcheck.txt"
    nsExec::ExecToStack 'cmd /c powershell -NoProfile -ExecutionPolicy Bypass -File "$TEMP\alchess_verify_sig.ps1" > "$TEMP\alchess_sigcheck.txt" 2>NUL'
    Pop $R5

    StrCpy $R6 ""
    FileOpen $R4 "$TEMP\alchess_sigcheck.txt" r
    ${If} $R4 != ""
        FileRead $R4 $R6
        FileClose $R4
    ${EndIf}
    Delete "$TEMP\alchess_sigcheck.txt"
    Delete "$TEMP\alchess_verify_sig.ps1"

    StrCpy $R7 $R6 5
    StrCmp $R7 "VALID" vvs_valid vvs_invalid

    vvs_valid:
        StrCpy $R9 "VALID"
        Return
    vvs_invalid:
        StrCpy $R9 "INVALID"
        Return
FunctionEnd

; ---------------------------------------------------------------------------
;  ProbeStockfish
;  Lance l'executable Stockfish avec "quit" en entree pour verifier qu'il
;  fonctionne sur ce CPU. Equivalent de Invoke-StockfishProbe dans le .ps1.
;
;  ATTENTION TIMEOUT : nsExec::ExecToStack attend indefiniment la fin du
;  process. Pour eviter un blocage, on passe "quit" via une redirection
;  stdin depuis un fichier temporaire (cmd /c < fichier). Si Stockfish
;  demarre normalement, il lit "quit" et quitte immediatement (exit code 0).
;  Si le binaire crashe (illegal instruction), le code de sortie est
;  0xC000001D (-1073741795).
;
;  Entree : $R0 = chemin vers stockfish.exe
;  Sortie : $R3 = code de sortie (0 = OK, -1073741795 = illegal instruction)
;
;  NOTE : contrairement au .ps1 qui utilisait Start-Process avec timeout
;  explicite (5s), NSIS n'a pas de timeout natif pour nsExec. Le risque
;  theorique de blocage est mitige par le fait que Stockfish lit toujours
;  stdin au demarrage (meme les variantes incompatibles crashent avant la
;  boucle UCI). Si un binaire ne reagit pas a "quit", l'installeur se
;  bloquerait — accepte pour l'instant, pas de meilleure solution NSIS.
; ---------------------------------------------------------------------------
Function ProbeStockfish
    ; Creer le fichier stdin avec "quit"
    FileOpen $R4 "$TEMP\sf_probe_in.txt" w
    FileWrite $R4 "quit$\r$\n"
    FileClose $R4

    ; Lancer Stockfish avec redirection stdin depuis le fichier
    ; La syntaxe cmd /c ... < file fonctionne avec nsExec
    nsExec::ExecToStack 'cmd /c "$R0" < "$TEMP\sf_probe_in.txt"'
    Pop $R3  ; exit code
    Pop $R5  ; output (ignore)

    ; Nettoyer le fichier temporaire
    Delete "$TEMP\sf_probe_in.txt"
FunctionEnd

; ---------------------------------------------------------------------------
;  CleanupStockfishVariant
;  Supprime la variante Stockfish en echec. Garde-fou : ne supprime que le
;  sous-dossier stockfish/, jamais engines/ entier (qui contient Maia/Rodent).
;  Equivalent du bloc "Remove-Item ... -ne (Resolve-Path $ENGINES_DIR)"
;  dans install_alchess.ps1.
;
;  Entree : $R0 = chemin vers stockfish.exe qui a echoue
; ---------------------------------------------------------------------------
Function CleanupStockfishVariant
    ; Determiner le dossier parent de l'exe
    ; L'exe est dans $EXEDIR\engines\stockfish\stockfish-xxx.exe
    ; On veut supprimer $EXEDIR\engines\stockfish\ mais JAMAIS $EXEDIR\engines\
    ; Strategie : supprimer uniquement $EXEDIR\${ENGINES_SUBDIR}\stockfish (chemin fixe)
    ; car c'est toujours le dossier d'extraction de l'asset officiel
    IfFileExists "$INSTDIR\${ENGINES_SUBDIR}\stockfish\*.*" do_cleanup skip_cleanup

    do_cleanup:
        DetailPrint "  Nettoyage du dossier stockfish echoue..."
        RMDir /r "$INSTDIR\${ENGINES_SUBDIR}\stockfish"
        Return

    skip_cleanup:
        ; L'exe etait peut-etre directement dans engines/ (cas anormal)
        ; Supprimer seulement l'exe, pas le dossier engines/ entier
        Delete "$R0"
        Return
FunctionEnd

; ---------------------------------------------------------------------------
;  TryStockfishVariant
;  Installe Stockfish (version figee ${SF_VERSION}/${SF_ASSET}) : telecharge,
;  verifie l'empreinte SHA-256, extrait, teste.
;  Sortie : $StockfishOK = 1 si succes, 0 sinon
;
;  EXTRACTION ZIP (#56) : realisee via le plugin nsisunz (nsisunz::UnzipToLog),
;  installe dans /usr/share/nsis/Plugins/ (meme processus qu'Inetc en #51).
;  NSIS n'ayant pas de dezipage natif, ce plugin est requis pour extraire
;  l'asset Stockfish telecharge.
; ---------------------------------------------------------------------------
Function TryStockfishVariant
    StrCpy $StockfishOK 0

    ; 1. Telecharger
    StrCpy $R0 "${SF_URL}"
    Call DownloadStockfish
    StrCmp $R2 "OK" dl_ok dl_fail

    dl_fail:
        DetailPrint "  Echec telechargement (${SF_VERSION}) : $R2"
        Delete "$TEMP\stockfish.zip"
        Return

    dl_ok:
        DetailPrint "  Telechargement reussi."

        ; 1bis. Empreinte SHA-256 verifiee AVANT toute extraction (issue
        ; #563, SEC-022). En cas d'ecart : rien n'est extrait ni execute, le
        ; fichier telecharge est supprime, et c'est affiche clairement.
        DetailPrint "  Verification de l'empreinte SHA-256..."
        StrCpy $R0 "$TEMP\stockfish.zip"
        StrCpy $R1 "${SF_SHA256}"
        Call VerifyFileSha256
        StrCmp $R2 "OK" sha_ok sha_bad

        sha_bad:
            DetailPrint "================================================"
            DetailPrint "ECHEC : empreinte SHA-256 invalide pour ${SF_ASSET}"
            DetailPrint "(telechargement corrompu, incomplet, ou fichier modifie)."
            DetailPrint "Rien n'est extrait ni execute. Suppression du fichier."
            DetailPrint "================================================"
            Delete "$TEMP\stockfish.zip"
            Return

        sha_ok:
            DetailPrint "  Empreinte verifiee."

        ; 2. Creer le dossier engines s'il n'existe pas
        IfFileExists "$INSTDIR\${ENGINES_SUBDIR}\*.*" extract_zip create_engines_dir

        create_engines_dir:
            CreateDirectory "$INSTDIR\${ENGINES_SUBDIR}"

        extract_zip:
            ; ============================================================
            ; Extraction ZIP via plugin nsisunz (installe systeme, #56)
            ; ============================================================
            ; NSIS n'a pas de dezipage natif. Le plugin nsisunz
            ; (nsisunz::UnzipToLog) est desormais installe dans
            ; /usr/share/nsis/Plugins/ (issue #56, meme processus qu'Inetc
            ; en #51). Choix nsisunz plutot que ZipDLL : origine zlib/NSIS,
            ; contrainte de licence moindre. AlChess etant sous GPL v3, les
            ; deux auraient convenu ; nsisunz privilegie par prudence.
            ; ============================================================
            DetailPrint "  Extraction..."
            nsisunz::UnzipToLog "$TEMP\stockfish.zip" "$INSTDIR\${ENGINES_SUBDIR}"
            Pop $R6  ; "success" ou message d'erreur
            StrCmp $R6 "success" extract_ok extract_fail

        extract_fail:
            DetailPrint "  Echec extraction : $R6"
            Delete "$TEMP\stockfish.zip"
            Return

        extract_ok:
            Delete "$TEMP\stockfish.zip"

        ; 3. Trouver l'executable (apres extraction)
        ; L'asset Stockfish s'extrait dans stockfish/stockfish-windows-x86-64[-variante].exe
        FindFirst $R6 $R7 "$INSTDIR\${ENGINES_SUBDIR}\stockfish\stockfish*.exe"
        StrCmp $R6 "" no_exe_found found_exe

        no_exe_found:
            DetailPrint "  Aucun executable trouve apres extraction."
            FindClose $R6
            ; A ce stade $R0 contient ENCORE le chemin de "$TEMP\stockfish.zip"
            ; (reutilise pour la verification d'empreinte ci-dessus, jamais
            ; reassigne depuis car aucun exe n'a ete trouve — la reaffectation
            ; en chemin d'executable n'a lieu que dans found_exe). Or
            ; CleanupStockfishVariant fait "Delete $R0" dans sa branche
            ; skip_cleanup : sans ce reset, il supprimerait a tort le zip deja
            ; efface plus haut (sans effet utile, mais trompeur). On vide $R0
            ; pour neutraliser ce cas. (bug latent releve en relecture #55,
            ; corrige #56 ; commentaire mis a jour #563)
            StrCpy $R0 ""
            Call CleanupStockfishVariant
            Return

        found_exe:
            StrCpy $R0 "$INSTDIR\${ENGINES_SUBDIR}\stockfish\$R7"
            FindClose $R6
            DetailPrint "  Executable trouve : $R0"

        ; 4. Test d'execution reel (probe)
        DetailPrint "  Test d'execution..."
        Call ProbeStockfish

        ; Verifier le code de sortie
        IntCmp $R3 0 probe_ok check_illegal check_illegal

        check_illegal:
            IntCmp $R3 ${EXIT_ILLEGAL_INSTRUCTION} probe_illegal probe_other probe_other

        probe_illegal:
            DetailPrint "  ECHEC : illegal instruction (CPU incompatible)."
            DetailPrint "  Code de sortie : $R3"
            Call CleanupStockfishVariant
            Return

        probe_other:
            ; Autre code de sortie non-zero : peut etre une erreur mineure
            ; On considere que si ce n'est pas "illegal instruction", ca passe
            ; (meme comportement que le .ps1 qui ne testait que -1073741795)
            DetailPrint "  Code de sortie : $R3 (non fatal, on continue)"

        probe_ok:
            DetailPrint "  Stockfish (${SF_VERSION}) installe et fonctionnel !"
            StrCpy $StockfishOK 1
            Return
FunctionEnd

; ============================================================================
;  FONCTIONS UTILITAIRES POUR GIT (issue #88 — auto-update via git pull)
; ============================================================================
;  Contexte : le lanceur 2-Lancer_AlChess.bat fait desormais un "git pull"
;  silencieux a chaque demarrage (issue #88) pour que les mises a jour
;  d'AlChess arrivent sans telechargement manuel. Pour que ce pull fonctionne,
;  $EXEDIR doit etre un vrai depot git — ces fonctions detectent/installent
;  git, puis transforment $EXEDIR en depot (clone si absent, pull sinon).
;
;  ADAPTATION A L'ARCHITECTURE REELLE (ecart assume avec la demande #88) :
;  la demande #88 parle de $INSTDIR et de remplacer "l'extraction ZIP" de
;  l'app par un git clone. Ce .nsi n'a PAS d'InstallDir ni d'extraction ZIP
;  de l'app (voir architecture en tete de fichier, issue #52) : il se
;  co-localise sur $EXEDIR, dossier DEJA rempli par l'app (ZIP de release
;  extrait manuellement par l'utilisateur avant de lancer AlChess_Setup.exe).
;  SyncGitRepo utilise donc $EXEDIR partout ou la demande disait $INSTDIR, et
;  NE FAIT PAS Abort si le clone echoue parce que $EXEDIR est deja rempli
;  (cas actuel normal) : le code deja present reste utilise tel quel, sans
;  auto-update tant que $EXEDIR n'est pas un vrai clone git. Un vrai clone
;  "premiere installation" necessitera un futur chantier de packaging
;  (bootstrapper minimal livre seul, sans le ZIP de l'app) — voir issue #88.
; ---------------------------------------------------------------------------

; ---------------------------------------------------------------------------
;  EnsureGitInstalled
;  Teste "git --version" ; si absent, installe via winget (meme pattern que
;  InstallPython312NSIS, phase 3bis, issue #60). Abort avec message clair si
;  git reste indisponible apres tentative winget.
; ---------------------------------------------------------------------------
Function EnsureGitInstalled
    DetailPrint "================================================"
    DetailPrint "Verification de Git"
    DetailPrint "================================================"

    nsExec::ExecToStack 'cmd /c git --version'
    Pop $R0
    Pop $R1
    IntCmp $R0 0 git_present git_absent git_absent

    git_present:
        DetailPrint "  Git detecte : $R1"
        Return

    git_absent:
        DetailPrint "  Git non trouve. Tentative d'installation via winget..."
        nsExec::ExecToStack 'cmd /c winget --version'
        Pop $R0
        Pop $R1
        IntCmp $R0 0 winget_available winget_unavailable winget_unavailable

        winget_unavailable:
            DetailPrint "================================================"
            DetailPrint "ECHEC : ni Git ni winget ne sont disponibles."
            DetailPrint "================================================"
            MessageBox MB_OK|MB_ICONSTOP "Git n'est pas installe et winget n'est pas disponible pour l'installer automatiquement.$\r$\n$\r$\nInstallez Git manuellement depuis :$\r$\nhttps://git-scm.com/download/win$\r$\n$\r$\npuis relancez cet installeur."
            Abort

        winget_available:
            DetailPrint "  Installation de Git via winget (le telechargement peut prendre un moment)..."
            nsExec::ExecToLog 'cmd /c winget install --id Git.Git -e --silent --accept-source-agreements --accept-package-agreements'
            Pop $R0
            IntCmp $R0 0 winget_git_ok winget_git_fail winget_git_fail

        winget_git_fail:
            DetailPrint "================================================"
            DetailPrint "ECHEC : l'installation de Git via winget a echoue (code $R0)."
            DetailPrint "================================================"
            MessageBox MB_OK|MB_ICONSTOP "L'installation de Git via winget a echoue (code $R0).$\r$\n$\r$\nInstallez Git manuellement depuis :$\r$\nhttps://git-scm.com/download/win$\r$\n$\r$\npuis relancez cet installeur."
            Abort

        winget_git_ok:
            ; PATH pas forcement rafraichi dans ce process (meme remarque que
            ; pour Python, phase 3bis) : re-tester directement.
            nsExec::ExecToStack 'cmd /c git --version'
            Pop $R0
            Pop $R1
            IntCmp $R0 0 git_now_ok git_still_missing git_still_missing

        git_still_missing:
            DetailPrint "================================================"
            DetailPrint "Git installe mais pas encore detecte dans ce process."
            DetailPrint "================================================"
            MessageBox MB_OK|MB_ICONEXCLAMATION "Git a ete installe mais n'est pas encore detecte par l'installeur.$\r$\n$\r$\nRedemarrez votre PC puis relancez cet installeur."
            Abort

        git_now_ok:
            DetailPrint "  Git installe et detecte : $R1"
            Return
FunctionEnd

; ---------------------------------------------------------------------------
;  GetLatestTag
;  Execute "git tag --sort=-version:refname" dans $EXEDIR (tri decroissant :
;  le plus recent en premier), redirige la sortie vers un fichier temporaire
;  et n'en lit que la premiere ligne — memes FileOpen/FileRead/FileClose que
;  TryPy0p ci-dessus, pour rester coherent avec le reste du fichier plutot que
;  de jongler avec des boucles "for /f" imbriquees dans une commande nsExec
;  (issue #90, suite #89).
;  Sortie : $LatestTag = nom du tag le plus recent (ex. "v1.3.0"), ou "" si
;  aucun tag n'existe ou si la commande a echoue.
; ---------------------------------------------------------------------------
Function GetLatestTag
    StrCpy $LatestTag ""

    nsExec::ExecToStack 'cmd /c git -C "$INSTDIR" tag --sort=-version:refname > "$TEMP\alchess_tags.txt" 2>NUL'
    Pop $R0  ; exit code
    Pop $R1  ; output (vide car redirige)
    IntCmp $R0 0 tags_listed tags_list_fail tags_list_fail

    tags_list_fail:
        Delete "$TEMP\alchess_tags.txt"
        Return

    tags_listed:
        FileOpen $R2 "$TEMP\alchess_tags.txt" r
        ${If} $R2 == ""
            Delete "$TEMP\alchess_tags.txt"
            Return
        ${EndIf}

        FileRead $R2 $TempLine
        FileClose $R2
        Delete "$TEMP\alchess_tags.txt"

        StrCmp $TempLine "" no_tag_found 0

        ; FileRead conserve la fin de ligne ($\r$\n) : la retirer.
        StrLen $R3 $TempLine
        ${If} $R3 > 0
            IntOp $R3 $R3 - 1
            trim_tag_loop:
                IntCmp $R3 0 trim_tag_done 0 trim_tag_done
                StrCpy $R4 $TempLine 1 $R3
                StrCmp $R4 "$\r" do_trim_tag 0
                StrCmp $R4 "$\n" do_trim_tag 0
                Goto trim_tag_done
                do_trim_tag:
                    StrCpy $TempLine $TempLine $R3
                    IntOp $R3 $R3 - 1
                    Goto trim_tag_loop
        ${EndIf}
        trim_tag_done:
        StrCpy $LatestTag $TempLine
        Return

    no_tag_found:
        Return
FunctionEnd

; ---------------------------------------------------------------------------
;  SyncGitRepo
;  Transforme $EXEDIR en depot git a jour sur le DERNIER TAG DE RELEASE (pas
;  master : pour la securite, on ne tire que les versions explicitement
;  taguees — issue #90, suite #89) : fetch des tags + checkout du plus recent
;  si $EXEDIR est deja un depot (dossier .git present), sinon convertit le
;  dossier existant en depot git via "git init" + "git remote add" + "git
;  fetch --depth=1 --tags" + checkout du dernier tag — "git clone" ne peut
;  jamais aboutir ici car $EXEDIR est deja rempli par le ZIP de release (git
;  refuse de cloner dans un dossier non vide). Chaque etape est testee
;  individuellement ; en cas d'echec sur l'une d'elles, on logue l'erreur et
;  on Return SANS Abort (voir note d'adaptation en tete de section) — l'app
;  deja presente reste utilisable, seule la mise a jour auto est indisponible
;  tant que $EXEDIR n'est pas un vrai clone git avec au moins un tag distant.
; ---------------------------------------------------------------------------
Function SyncGitRepo
    DetailPrint "================================================"
    DetailPrint "Synchronisation du code AlChess (Git)"
    DetailPrint "================================================"

    nsExec::ExecToLog 'cmd /c where git >> "$INSTDIR\alchess_install_debug.log" 2>&1'
    Pop $R0

    IfFileExists "$INSTDIR\.git\*.*" repo_present repo_absent

    repo_present:
        DetailPrint "  Depot git existant detecte — recherche du dernier tag de release..."
        nsExec::ExecToLog 'cmd /c git -C "$INSTDIR" fetch --tags origin'
        Pop $R0
        StrCpy $LogMsg "SyncGitRepo git fetch : $R0"
        Call LogCheckpoint
        IntCmp $R0 0 present_fetch_ok present_fetch_fail present_fetch_fail

        present_fetch_fail:
            DetailPrint "  AVERTISSEMENT : git fetch --tags a echoue (code $R0) — version locale conservee."
            Return

        present_fetch_ok:
            Call GetLatestTag
            StrCpy $LogMsg "SyncGitRepo GetLatestTag result : $LatestTag"
            Call LogCheckpoint
            StrCmp $LatestTag "" present_no_tag 0

            DetailPrint "  Dernier tag de release : $LatestTag — checkout..."
            nsExec::ExecToLog 'cmd /c git -C "$INSTDIR" checkout "$LatestTag"'
            Pop $R0
            StrCpy $LogMsg "SyncGitRepo git checkout : $R0"
            Call LogCheckpoint
            IntCmp $R0 0 present_checkout_ok present_checkout_fail present_checkout_fail

        present_checkout_fail:
            DetailPrint "  AVERTISSEMENT : git checkout a echoue (code $R0) — version locale conservee."
            Return

        present_checkout_ok:
            DetailPrint "  Code AlChess a jour (version $LatestTag)."
            Return

        present_no_tag:
            DetailPrint "  AVERTISSEMENT : aucun tag de version trouve sur le depot distant — version locale conservee."
            Return

    repo_absent:
        ; $INSTDIR est vide a la premiere installation : git init + remote add +
        ; fetch --depth=1 --tags + checkout du dernier tag = equivalent d'un clone.
        DetailPrint "  Aucun depot git dans $INSTDIR — conversion en depot (init+fetch+checkout tag)..."

        nsExec::ExecToLog 'cmd /c git -C "$INSTDIR" init'
        Pop $R0
        StrCpy $LogMsg "SyncGitRepo git init : $R0"
        Call LogCheckpoint
        IntCmp $R0 0 sync_init_ok sync_init_fail sync_init_fail

        sync_init_fail:
            DetailPrint "  AVERTISSEMENT : git init a echoue (code $R0) — l'application deja presente est conservee."
            Return

        sync_init_ok:
            nsExec::ExecToLog 'cmd /c git -C "$INSTDIR" remote add origin https://github.com/AlainDelree/AlChess.git'
            Pop $R0
            StrCpy $LogMsg "SyncGitRepo git remote add : $R0"
            Call LogCheckpoint
            IntCmp $R0 0 sync_remote_ok sync_remote_fail sync_remote_fail

        sync_remote_fail:
            DetailPrint "  AVERTISSEMENT : git remote add a echoue (code $R0) — l'application deja presente est conservee."
            Return

        sync_remote_ok:
            nsExec::ExecToLog 'cmd /c git -C "$INSTDIR" fetch --depth=1 --tags origin'
            Pop $R0
            StrCpy $LogMsg "SyncGitRepo git fetch : $R0"
            Call LogCheckpoint
            IntCmp $R0 0 sync_fetch_ok sync_fetch_fail sync_fetch_fail

        sync_fetch_fail:
            DetailPrint "  AVERTISSEMENT : git fetch a echoue (code $R0) — l'application deja presente est conservee."
            Return

        sync_fetch_ok:
            Call GetLatestTag
            StrCpy $LogMsg "SyncGitRepo GetLatestTag result : $LatestTag"
            Call LogCheckpoint
            StrCmp $LatestTag "" sync_no_tag 0

            DetailPrint "  Dernier tag de release : $LatestTag — checkout..."
            nsExec::ExecToLog 'cmd /c git -C "$INSTDIR" checkout "$LatestTag"'
            Pop $R0
            StrCpy $LogMsg "SyncGitRepo git checkout : $R0"
            Call LogCheckpoint
            IntCmp $R0 0 sync_checkout_ok sync_checkout_fail sync_checkout_fail

        sync_checkout_fail:
            DetailPrint "  AVERTISSEMENT : git checkout a echoue (code $R0) — l'application deja presente est conservee."
            Return

        sync_checkout_ok:
            DetailPrint "  Depot git initialise avec succes : $INSTDIR est maintenant un vrai clone AlChess (version $LatestTag)."
            Return

        sync_no_tag:
            DetailPrint "  AVERTISSEMENT : aucun tag de version trouve — depot git initialise sans checkout, application deja presente conservee."
            Return
FunctionEnd

; ============================================================================
;  SECTIONS DE CONFIGURATION
;  Toutes co-localisees sur $INSTDIR (%LOCALAPPDATA%\AlChess). Remplies
;  progressivement (phases 3-5).
; ============================================================================

SectionGroup "Configuration AlChess" SecGroupConfig

    ; -- Phase Git (issue #88) : depot git + auto-update ----------------------
    ; DOIT s'executer avant SecPython/SecVenv : requirements.txt (utilise par
    ; SecVenv) doit venir du code deja synchronise ici.
    Section "Synchronisation Git" SecGit
        CreateDirectory "$INSTDIR"
        Call EnsureGitInstalled
        Call SyncGitRepo
    SectionEnd

    ; -- Phase 3 : portage de Get-Python312 / Install-Python312 --------------
    Section "Verification Python" SecPython
        DetailPrint "Racine de configuration (EXEDIR) : $INSTDIR"
        DetailPrint "================================================"
        DetailPrint "Recherche de Python ${MIN_PYTHON_MAJOR}.${MIN_PYTHON_MINOR}+..."
        DetailPrint "================================================"

        ; Initialiser la variable resultat
        StrCpy $PythonExe ""

        ; Strategie 1 : py -0p
        Call TryPy0p
        StrCmp $PythonExe "" try_path found_python

        try_path:
            ; Strategie 2 : python dans le PATH
            Call TryPythonInPath
            StrCmp $PythonExe "" try_scan found_python

        try_scan:
            ; Strategie 3 : scan des dossiers standards
            Call TryScanStandardDirs
            StrCmp $PythonExe "" no_python found_python

        found_python:
            DetailPrint "================================================"
            DetailPrint "Python detecte : $PythonExe"
            DetailPrint "================================================"
            DetailPrint "  venv cible : $INSTDIR\${VENV_SUBDIR}"

            ; issue #181 (suite essai2) : avertissement non-bloquant si ce
            ; Python deja present sur le systeme est une pre-release ou une
            ; version ancienne (< 3.10) — cas que la detection ci-dessus ne
            ; filtre pas correctement (voir commentaire de la fonction).
            ; Non appele apres InstallPython312NSIS (winget) : cette voie
            ; installe toujours une 3.12 stable, jamais concernee.
            Call CheckPythonVersionWarning

            Goto end_python_section

        no_python:
            DetailPrint "================================================"
            DetailPrint "AUCUN Python ${MIN_PYTHON_MAJOR}.${MIN_PYTHON_MINOR}+ detecte."
            DetailPrint "================================================"
            DetailPrint "Tentative d'installation automatique via winget (phase 3bis, #60)..."

            ; Phase 3bis (#60) : installer Python automatiquement au lieu de se
            ; contenter d'un message d'echec. InstallPython312NSIS gere seule les
            ; cas d'echec (winget absent, install ratee, non detecte apres
            ; install) : message clair + lien manuel + Abort propre. Si elle
            ; Return, l'install a reussi ET $PythonExe est renseigne (via le
            ; re-scan TryScanStandardDirs).
            Call InstallPython312NSIS

            DetailPrint "================================================"
            DetailPrint "Python installe automatiquement avec succes : $PythonExe"
            DetailPrint "================================================"
            DetailPrint "  venv cible : $INSTDIR\${VENV_SUBDIR}"

        end_python_section:
    SectionEnd

    ; -- Phase 3ter : portage de New-Venv (issue #61) ------------------------
    ; Equivalent de la fonction New-Venv (install_alchess.ps1 ~l.168-188).
    ;
    ; POURQUOI CETTE SECTION EXISTE (la vraie cause du plantage au lancement) :
    ; jusqu'ici le .nsi detectait/installait Python (phases 3 / 3bis) puis
    ; affichait un DetailPrint "venv cible : ..." SANS jamais creer le venv ni
    ; installer les dependances. Resultat observe en VM reelle (Windows 11 Pro,
    ; test de bout en bout) : meme avec Python correctement detecte,
    ; 2-Lancer_AlChess.ps1 plantait au lancement ("python.exe n'est pas
    ; reconnu") car $EXEDIR\venv n'existait pas. New-Venv n'avait JAMAIS ete
    ; portee en NSIS. Cette section comble enfin cette lacune.
    ;
    ; ORDRE D'EXECUTION : cette section est declaree JUSTE APRES SecPython dans
    ; le SectionGroup. NSIS execute les sections dans l'ordre de declaration
    ; (aucune dependance explicite entre sections ici), donc $PythonExe est
    ; deja renseigne — soit par la detection (phase 3), soit par l'installation
    ; auto winget (phase 3bis). Si Python n'avait pas ete trouve, SecPython
    ; aurait deja Abort (via InstallPython312NSIS) et cette section ne
    ; s'executerait pas. $PythonExe est une variable globale, donc sa valeur
    ; persiste d'une section a l'autre.
    ;
    ; $PythonExe peut valoir soit un chemin complet (strategies 1/3), soit la
    ; simple chaine "python" (strategie 2, python dans le PATH). Les deux formes
    ; conviennent a nsExec (CreateProcess resout "python" via le PATH), tout
    ; comme le .ps1 qui appelle "& $pyCmd -m venv" avec le meme $pyCmd.
    Section "Environnement virtuel (venv)" SecVenv
        DetailPrint "================================================"
        DetailPrint "Creation de l'environnement virtuel (venv)"
        DetailPrint "================================================"
        DetailPrint "  venv cible : $INSTDIR\${VENV_SUBDIR}"
        DetailPrint "  Python utilise : $PythonExe"

        ; -- DIAGNOSTIC #65 (suite #64) ---------------------------------------
        ; Le venv disparaissait en < 0.1s au CHECKPOINT 1 (log #64) : on
        ; soupconne que $PythonExe pointe vers un faux interpreteur (stub
        ; d'alias Windows Store) et que les commandes nsExec ne font rien tout
        ; en retournant 0. On journalise donc AVANT toute creation :
        ;   - la valeur EXACTE de $PythonExe ;
        ;   - le comportement d'un simple "--version" (code de sortie + sortie
        ;     redirigee dans le meme fichier log) pour confirmer si cet
        ;     interpreteur est reellement fonctionnel.
        StrCpy $LogMsg "PYTHONEXE UTILISE : $PythonExe"
        Call LogCheckpoint

        ; Test direct et independant : "$PythonExe" --version, sortie (stdout +
        ; stderr) redirigee dans le fichier log via cmd /c, puis code de sortie.
        nsExec::ExecToLog 'cmd /c ""$PythonExe" --version >> "$INSTDIR\alchess_install_debug.log" 2>&1"'
        Pop $R0
        StrCpy $LogMsg "CODE SORTIE python --version : $R0"
        Call LogCheckpoint

        ; 1. Le venv existe-t-il deja ? (equivalent Test-Path venv\Scripts\python.exe)
        IfFileExists "$INSTDIR\${VENV_SUBDIR}\Scripts\python.exe" venv_present venv_needed

        venv_needed:
            ; 2. Creer le venv. ExecToLog (pas ExecToStack) pour afficher la
            ;    progression : la creation d'un venv prend quelques secondes,
            ;    utile de montrer que ca travaille (comme winget en phase 3bis).
            DetailPrint "Creation du venv en cours (peut prendre quelques secondes)..."
            nsExec::ExecToLog '"$PythonExe" -m venv "$INSTDIR\${VENV_SUBDIR}"'
            Pop $R0  ; code de sortie (ExecToLog ne pousse que le code)
            ; -- DIAGNOSTIC #65 : code de sortie exact (pas 0/non-0 traduit) --
            StrCpy $LogMsg "CODE SORTIE creation venv : $R0"
            Call LogCheckpoint
            ; Le DOSSIER venv existe-t-il (meme vide) ? Distingue "rien cree du
            ; tout" de "dossier cree mais python.exe/pip.exe manquants dedans".
            IfFileExists "$INSTDIR\${VENV_SUBDIR}\*.*" venv_dir_present venv_dir_absent
            venv_dir_present:
                StrCpy $LogMsg "DOSSIER VENV : PRESENT"
                Goto venv_dir_logged
            venv_dir_absent:
                StrCpy $LogMsg "DOSSIER VENV : ABSENT"
            venv_dir_logged:
                Call LogCheckpoint
            IntCmp $R0 0 venv_created venv_create_fail venv_create_fail

        venv_create_fail:
            ; Equivalent de Write-Fail "Failed to create the venv." + exit 1.
            ; Echec bloquant : sans venv, l'app ne peut PAS demarrer du tout.
            DetailPrint "================================================"
            DetailPrint "ECHEC : impossible de creer l'environnement virtuel (code $R0)."
            DetailPrint "================================================"
            MessageBox MB_OK|MB_ICONSTOP "Impossible de creer l'environnement virtuel (venv) (code $R0).$\r$\n$\r$\nAlChess ne pourra pas demarrer sans cet environnement.$\r$\nVerifiez que Python 3.12 est correctement installe, puis relancez cet installeur."
            Abort

        venv_created:
            DetailPrint "  venv cree avec succes."
            Goto install_deps

        venv_present:
            DetailPrint "  venv deja present — mise a jour des dependances."

        ; 3. Installer / mettre a jour les dependances (dans les deux cas :
        ;    venv fraichement cree OU deja present). Equivalent des deux appels
        ;    pip du .ps1 (upgrade pip, puis install -r requirements.txt).
        install_deps:
            DetailPrint "Mise a jour de pip..."
            nsExec::ExecToLog '"$INSTDIR\${VENV_SUBDIR}\Scripts\pip.exe" install --upgrade pip --quiet'
            Pop $R0  ; code de sortie
            ; -- DIAGNOSTIC #65 : code de sortie exact --
            StrCpy $LogMsg "CODE SORTIE pip upgrade : $R0"
            Call LogCheckpoint
            ; L'echec de la mise a jour de pip n'est PAS bloquant : le pip fourni
            ; par le venv est generalement suffisant pour installer les deps.
            IntCmp $R0 0 pip_upgrade_ok pip_upgrade_warn pip_upgrade_warn

        pip_upgrade_warn:
            DetailPrint "  AVERTISSEMENT : echec de la mise a jour de pip (code $R0)."
            DetailPrint "  On continue avec le pip du venv."

        pip_upgrade_ok:
            DetailPrint "Installation des dependances (requirements.txt)..."
            nsExec::ExecToLog '"$INSTDIR\${VENV_SUBDIR}\Scripts\pip.exe" install -r "$INSTDIR\requirements.txt" --quiet'
            Pop $R0  ; code de sortie
            ; -- DIAGNOSTIC #65 : code de sortie exact --
            StrCpy $LogMsg "CODE SORTIE pip install -r requirements : $R0"
            Call LogCheckpoint
            IntCmp $R0 0 deps_ok deps_fail deps_fail

        deps_fail:
            ; CHOIX DOCUMENTE (issue #61) : en cas d'echec de l'installation des
            ; dependances, on affiche un message clair MAIS on ne fait PAS Abort.
            ; Raison : contrairement a la creation du venv (sans quoi rien ne
            ; demarre), une install de deps partiellement echouee peut laisser
            ; l'app fonctionner en partie (ex. une seule dependance optionnelle
            ; manquante). Aborter effacerait tout le travail deja fait alors que
            ; l'utilisateur pourra souvent relancer "pip install -r
            ; requirements.txt" a la main. Choix prudent, coherent avec l'esprit
            ; du reste du chantier (on prefere documenter plutot que deviner un
            ; comportement destructeur).
            DetailPrint "================================================"
            DetailPrint "AVERTISSEMENT : l'installation des dependances a echoue (code $R0)."
            DetailPrint "================================================"
            DetailPrint "AlChess pourrait ne pas fonctionner correctement."
            DetailPrint "Vous pouvez reessayer manuellement en ouvrant un terminal"
            DetailPrint "dans ce dossier et en lancant :"
            DetailPrint "  venv\Scripts\pip.exe install -r requirements.txt"
            MessageBox MB_OK|MB_ICONEXCLAMATION "L'installation des dependances Python a echoue (code $R0).$\r$\n$\r$\nAlChess pourrait ne pas fonctionner correctement.$\r$\n$\r$\nVous pourrez reessayer plus tard en ouvrant un terminal dans ce dossier et en lancant :$\r$\n  venv\Scripts\pip.exe install -r requirements.txt"
            Goto end_venv_section

        deps_ok:
            DetailPrint "  Dependances installees avec succes."

            ; -- CHECKPOINT 1 (diagnostic #64, suite #62) --------------------
            ; venv cree + dependances installees avec succes. On borne ici
            ; l'etat du venv juste apres sa creation reussie, puis a nouveau
            ; apres 1 seconde, pour detecter une disparition immediate.
            StrCpy $LogMsg "CHECKPOINT 1 - venv cree, deps installees"
            Call LogCheckpoint
            StrCpy $LogMsg "CHECKPOINT 1 - etat immediat du venv"
            Call LogVenvState
            Sleep 1000
            StrCpy $LogMsg "CHECKPOINT 1 - verification +1s"
            Call LogVenvState

        end_venv_section:
            DetailPrint "================================================"
            DetailPrint "Environnement virtuel pret."
            DetailPrint "================================================"
    SectionEnd

    ; -- Section 3b : Detection automatique du modele Chessnut (issue #82) ---
    ; Suite de #81 (scripts/detect_chessnut.py). Code de sortie :
    ;   0 = echiquier deja connu ou aucun echiquier branche
    ;   1 = nouveau modele detecte et enregistre automatiquement
    ;   2 = erreur (script absent, echiquier illisible, etc.)
    Section "Detection Chessnut" SecChessnut
        DetailPrint "Detection du modele Chessnut branche..."
        nsExec::ExecToLog '"$INSTDIR\${VENV_SUBDIR}\Scripts\python.exe" "$INSTDIR\scripts\detect_chessnut.py"'
        Pop $R0
        ${If} $R0 == 0
            DetailPrint "Echiquier detecte et deja reconnu, ou aucun echiquier branche."
            DetailPrint "Si votre echiquier n'est pas branche, branchez-le avant de lancer AlChess."
        ${ElseIf} $R0 == 1
            DetailPrint "Nouveau modele Chessnut detecte et enregistre automatiquement."
            MessageBox MB_OK "Un nouveau modele d'echiquier Chessnut a ete detecte et enregistre.$\r$\nAlChess le reconnaitra au prochain lancement."
        ${Else}
            DetailPrint "Avertissement : detection Chessnut non disponible (echiquier peut-etre absent)."
        ${EndIf}
    SectionEnd

    ; -- Phase 4 : portage de Install-Stockfish --------------------------------
    ; Equivalent de Install-Stockfish dans install_alchess.ps1 (issue #49).
    ; Version figee ${SF_VERSION}, empreinte SHA-256 verifiee avant extraction
    ; (issue #563, SEC-022 — cascade CPU avx2/sse41-popcnt/base retiree :
    ; depuis sf_19 un seul binaire Windows "universal", voir le grand
    ; commentaire pres de ${SF_VERSION} plus haut dans ce fichier).
    ;
    ; EXTRACTION ZIP (#56) : via plugin nsisunz, installe dans
    ; /usr/share/nsis/Plugins/ (meme processus qu'Inetc en #51).
    ; La chaine complete (telechargement Inetc + extraction nsisunz + probe)
    ; reste a valider en execution reelle sur VM Windows.
    Section "Installation Stockfish" SecStockfish
        DetailPrint "================================================"
        DetailPrint "Installation de Stockfish"
        DetailPrint "================================================"
        DetailPrint "  dossier moteurs : $INSTDIR\${ENGINES_SUBDIR}"
        DetailPrint "  version figee : ${SF_VERSION} (${SF_ASSET})"

        ; Initialiser le flag de succes
        StrCpy $StockfishOK 0

        ; Verifier si Stockfish est deja present
        FindFirst $R8 $R9 "$INSTDIR\${ENGINES_SUBDIR}\stockfish\stockfish*.exe"
        StrCmp $R8 "" sf_download already_present

        already_present:
            FindClose $R8
            DetailPrint "Stockfish deja present : $INSTDIR\${ENGINES_SUBDIR}\stockfish\$R9"
            DetailPrint "Installation sautee."
            StrCpy $StockfishOK 1
            Goto end_stockfish

        sf_download:
            FindClose $R8
            Call TryStockfishVariant
            IntCmp $StockfishOK 1 end_stockfish sf_failed sf_failed

        sf_failed:
            DetailPrint "================================================"
            DetailPrint "ECHEC : impossible d'installer Stockfish."
            DetailPrint "================================================"
            DetailPrint "Telechargez Stockfish manuellement depuis :"
            DetailPrint "  https://stockfishchess.org/download/"
            DetailPrint "et placez l'executable dans le dossier engines\"

        end_stockfish:
            DetailPrint "================================================"

            ; -- CHECKPOINT 3 (diagnostic #64, suite #62) --------------------
            ; Fin de l'installation de Stockfish. Si le venv a disparu ici mais
            ; etait present au checkpoint 1, la disparition survient PENDANT
            ; l'installation de Stockfish.
            StrCpy $LogMsg "CHECKPOINT 3 - fin SecStockfish"
            Call LogVenvState
    SectionEnd

    ; -- Phase 5 : portage de Install-VCRedist (issue #57) --------------------
    ; Equivalent de Install-VCRedist dans install_alchess.ps1.
    ;
    ; Le runtime Visual C++ est requis par lc0 (moteur Maia). L'installeur
    ; vc_redist.x64.exe porte un manifeste requireAdministrator. Contrairement
    ; a nsExec::ExecToStack (utilise pour Stockfish), qui passe par CreateProcess
    ; et NE declenche PAS l'elevation UAC, ExecShell passe par ShellExecuteEx
    ; et DECLENCHE correctement l'invite UAC pour un exe avec ce manifeste.
    ;
    ; LIMITE ACCEPTEE : ExecShell ne permet pas d'attendre la fin du process
    ; ni de recuperer son code de sortie nativement. Un plugin type
    ; "ExecShellWaitEx" ou "ShellExecAsUser" n'est pas installe par defaut.
    ; Alternative retenue : lancer l'installeur, attendre un delai fixe (5s),
    ; puis verifier la presence de MSVCP140.dll pour confirmer le succes.
    ; C'est moins precis qu'un code de sortie, mais suffisant pour notre cas
    ; d'usage (install silent d'un runtime officiel Microsoft).
    ;
    ; SIMPLIFICATION VS .PS1 : le test de connexion prealable (Test-Connection)
    ; est omis. Si le telechargement Inetc echoue, on affiche directement le
    ; message d'avertissement (equivalent au cas "pas de connexion" du .ps1).
    ; Resultat fonctionnellement identique, code plus simple.
    Section "Runtime Visual C++" SecVCRedist
        DetailPrint "================================================"
        DetailPrint "Runtime Visual C++ (requis pour Maia)"
        DetailPrint "================================================"

        ; Initialiser le flag
        StrCpy $VCRedistOK 0

        ; 1. Verifier si deja present.
        ; ATTENTION REDIRECTION WOW64 (issue #62 / #63) : cet installeur est un
        ; process 32-bit (sortie x86-unicode). Windows redirige silencieusement
        ; tout acces a $SYSDIR (System32) vers SysWOW64. Le MSVCP140.dll x64
        ; installe par vc_redist.x64.exe reside dans le VRAI System32 et n'etait
        ; donc jamais vu -> faux negatif systematique (retelechargement a chaque
        ; run). On utilise le chemin virtuel $WINDIR\Sysnative qui, pour un
        ; process 32-bit sur Windows 64-bit, pointe vers le vrai System32 sans
        ; passer par la redirection.
        IfFileExists "$WINDIR\Sysnative\MSVCP140.dll" vcredist_present vcredist_needed

        vcredist_present:
            DetailPrint "Runtime Visual C++ deja installe."
            StrCpy $VCRedistOK 1
            Goto end_vcredist

        vcredist_needed:
            DetailPrint "Runtime Visual C++ non detecte — telechargement..."

            ; 2. Telecharger via Inetc (meme methode que Stockfish)
            DetailPrint "  Source : ${VCREDIST_URL}"
            inetc::get /caption "Telechargement Visual C++ Runtime" "${VCREDIST_URL}" "$TEMP\vc_redist.x64.exe" /end
            Pop $R0  ; "OK" ou message d'erreur

            StrCmp $R0 "OK" vcredist_dl_ok vcredist_dl_fail

        vcredist_dl_fail:
            ; Echec telechargement : message equivalent au .ps1 (pas de connexion)
            DetailPrint "Echec du telechargement : $R0"
            DetailPrint "================================================"
            DetailPrint "AVERTISSEMENT : Le runtime Visual C++ n'a pas pu"
            DetailPrint "etre telecharge. Le moteur Maia (lc0) ne fonctionnera"
            DetailPrint "pas sans ce runtime."
            DetailPrint ""
            DetailPrint "Telechargez-le manuellement depuis :"
            DetailPrint "  https://aka.ms/vs/17/release/vc_redist.x64.exe"
            DetailPrint ""
            DetailPrint "Stockfish et les autres modes fonctionneront normalement."
            DetailPrint "================================================"
            ; Pas de MessageBox ici : l'echec de telechargement n'est pas bloquant
            ; (meme comportement que le .ps1 qui continue sans Maia)
            Goto end_vcredist

        vcredist_dl_ok:
            DetailPrint "  Telechargement reussi."

            ; Signature Authenticode verifiee AVANT toute execution (issue
            ; #563, SEC-022) : doit etre valide ET emise par Microsoft. En
            ; cas d'echec (y compris si le controle lui-meme ne peut pas se
            ; faire) : rien n'est execute, le fichier telecharge est
            ; supprime, et c'est affiche clairement.
            DetailPrint "  Verification de la signature numerique (doit etre Microsoft)..."
            StrCpy $R0 "$TEMP\vc_redist.x64.exe"
            Call VerifyVCRedistSignature
            StrCmp $R9 "VALID" vcredist_sig_ok vcredist_sig_invalid

        vcredist_sig_invalid:
            DetailPrint "================================================"
            DetailPrint "ECHEC : signature numerique invalide ou non-Microsoft"
            DetailPrint "pour vc_redist.x64.exe. Fichier supprime par securite,"
            DetailPrint "rien n'est execute."
            DetailPrint "================================================"
            Delete "$TEMP\vc_redist.x64.exe"
            Goto vcredist_install_fail

        vcredist_sig_ok:
            DetailPrint "  Signature verifiee (Microsoft)."
            DetailPrint "  Installation du runtime (invite UAC attendue)..."

            ; ================================================================
            ; POINT CRITIQUE : ELEVATION UAC
            ; ================================================================
            ; vc_redist.x64.exe porte un manifeste requireAdministrator.
            ; nsExec::ExecToStack (utilise pour Stockfish) passe par CreateProcess
            ; qui NE declenche PAS l'elevation automatique -> erreur.
            ; ExecShell passe par ShellExecuteEx qui DECLENCHE l'UAC.
            ;
            ; Syntaxe : ExecShell "open" "chemin" "parametres" SW_HIDE
            ; On passe /install /quiet /norestart comme le .ps1.
            ;
            ; LIMITE : ExecShell n'attend pas la fin du process. On ne peut pas
            ; recuperer le code de sortie (0=succes, 3010=redemarrage requis).
            ; Alternative : attendre un delai fixe puis verifier MSVCP140.dll.
            ; ================================================================
            ExecShell "open" "$TEMP\vc_redist.x64.exe" "/install /quiet /norestart" SW_HIDE

            ; Remplace le Sleep 5000 fixe par un polling : verifie MSVCP140.dll
            ; toutes les 2 secondes, jusqu'a 60 secondes au total. Laisse le temps
            ; a l'utilisateur de voir l'invite UAC et de cliquer "Oui" avant de
            ; conclure a un echec (le Sleep fixe de 5s etait beaucoup trop court
            ; pour une interaction humaine, confirme par test VM reel - issue #57).
            DetailPrint "  Installation en cours (repondez a l'invite de securite Windows si elle apparait)..."
            StrCpy $R1 0  ; compteur de tentatives (30 x 2s = 60s max)
        vcredist_poll_loop:
            Sleep 2000
            IntOp $R1 $R1 + 1
            IfFileExists "$WINDIR\Sysnative\MSVCP140.dll" vcredist_poll_done vcredist_poll_continue
        vcredist_poll_continue:
            ; Tant que le compteur < 30, on continue le polling ; sinon timeout.
            IntCmp $R1 30 vcredist_poll_done vcredist_poll_loop vcredist_poll_done

        vcredist_poll_done:
            ; Nettoyer le fichier telecharge
            Delete "$TEMP\vc_redist.x64.exe"

            ; Verification finale via la presence de MSVCP140.dll
            ; (chemin Sysnative : voir note redirection WOW64 issue #62 / #63)
            IfFileExists "$WINDIR\Sysnative\MSVCP140.dll" vcredist_install_ok vcredist_install_fail

        vcredist_install_ok:
            DetailPrint "Runtime Visual C++ installe avec succes."
            StrCpy $VCRedistOK 1
            Goto end_vcredist

        vcredist_install_fail:
            ; Echec d'installation : message + question Y/N comme le .ps1
            DetailPrint "================================================"
            DetailPrint "ECHEC : Le runtime Visual C++ n'a pas pu etre installe."
            DetailPrint ""
            DetailPrint "Le moteur Maia (lc0) ne fonctionnera pas sans ce runtime."
            DetailPrint "Stockfish et les autres modes fonctionneront normalement."
            DetailPrint ""
            DetailPrint "Pour corriger plus tard, telechargez et installez :"
            DetailPrint "  https://aka.ms/vs/17/release/vc_redist.x64.exe"
            DetailPrint "================================================"

            ; MessageBox Y/N : equivalent de Read-Host "Continue? (Y/N)" du .ps1
            MessageBox MB_YESNO|MB_ICONQUESTION "L'installation du runtime Visual C++ a echoue.$\r$\n$\r$\nLe moteur Maia ne fonctionnera pas sans ce runtime.$\r$\nStockfish et les autres modes fonctionneront normalement.$\r$\n$\r$\nContinuer l'installation sans le support Maia ?" IDYES vcredist_continue IDNO vcredist_abort

        vcredist_abort:
            DetailPrint "Installation annulee par l'utilisateur."
            Abort

        vcredist_continue:
            DetailPrint "Poursuite de l'installation sans le support Maia."

        end_vcredist:
            DetailPrint "================================================"

            ; -- CHECKPOINT 4 (diagnostic #64, suite #62) --------------------
            ; Fin de l'installation du runtime Visual C++. Si le venv etait
            ; present au checkpoint 3 mais absent ici, la disparition survient
            ; PENDANT l'installation du VC++ redist.
            StrCpy $LogMsg "CHECKPOINT 4 - fin SecVCRedist"
            Call LogVenvState
    SectionEnd

SectionGroupEnd

; ============================================================================
;  SECTION FINALE — RACCOURCI BUREAU + MESSAGE DE FIN (phase 6, issue #58)
; ============================================================================
;  Portage du bloc COM WScript.Shell de install_alchess.ps1 (~l.285-302).
;  Le raccourci cible TOUJOURS 2-Lancer_AlChess.bat (jamais le .ps1
;  directement) : le .bat encapsule l'appel PowerShell avec -ExecutionPolicy
;  Bypass, ce qui evite le blocage de policy au double-clic d'un .ps1.
;
;  NSIS a une instruction native (CreateShortcut) bien plus simple que le COM
;  du .ps1. En cas d'echec (dossier bureau protege, droits, etc.), on affiche
;  un avertissement NON bloquant — comme le .ps1 qui catch l'erreur COM sans
;  arreter l'installation.
; ============================================================================
Section "Raccourci bureau" SecShortcut
    ; -- CHECKPOINT 5 (diagnostic #64, suite #62) ------------------------
    ; Toute derniere verification, juste avant la creation du raccourci et la
    ; fin de l'installation. Si le venv est encore present ici, c'est qu'il ne
    ; disparait PAS pendant l'installation : le probleme est alors ailleurs
    ; (probablement au lancement de l'app, pas dans l'installeur).
    StrCpy $LogMsg "CHECKPOINT 5 - fin installation (avant raccourci)"
    Call LogVenvState

    DetailPrint "================================================"
    DetailPrint "Creation du raccourci bureau"
    DetailPrint "================================================"

    ; Definir le repertoire de travail (Start in) du raccourci : sans cela,
    ; le champ "Demarrer dans" du .lnk reste vide et le .bat ne retrouve pas
    ; ses chemins relatifs.
    SetOutPath "$INSTDIR"

    ; Reinitialiser le flag d'erreur avant CreateShortcut pour que IfErrors
    ; ne remonte pas une erreur laissee par une instruction anterieure.
    ClearErrors
    CreateShortcut "$DESKTOP\AlChess.lnk" "wscript.exe" \
        '"$INSTDIR\start_silent.vbs"' "$INSTDIR\alchess.ico" 0 SW_SHOWNORMAL "" "Launch AlChess"
    IfErrors shortcut_failed shortcut_ok

    shortcut_failed:
        DetailPrint "AVERTISSEMENT : impossible de creer le raccourci bureau."
        DetailPrint "  Vous pourrez lancer AlChess directement via :"
        DetailPrint "  $INSTDIR\2-Lancer_AlChess.bat"
        Goto end_shortcut

    shortcut_ok:
        DetailPrint "Raccourci cree : $DESKTOP\AlChess.lnk"

    end_shortcut:
        ; -- Message de fin, coherent avec install_alchess.ps1 -------------
        DetailPrint "================================================"
        DetailPrint "Configuration d'AlChess terminee."
        DetailPrint "================================================"
        DetailPrint "Pour lancer AlChess :"
        DetailPrint "  - double-cliquez le raccourci AlChess sur le bureau, OU"
        DetailPrint "  - double-cliquez 2-Lancer_AlChess.bat dans ce dossier."
        DetailPrint "AlChess ouvrira votre navigateur sur l'interface web."
        DetailPrint "================================================"
SectionEnd
