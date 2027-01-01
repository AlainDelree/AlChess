"""
nicsoft/tests/test_issue303_html_escaping.py — NicLink

Issue #303 : tout texte venu de l'extérieur (serveur, joueur, fichier PGN,
réponse LLM — demain Lichess) doit être échappé (esc()) ou inséré via
textContent avant d'atterrir dans le DOM. Garde-fou SANS NAVIGATEUR (analyse
statique du source, sur le modèle de test_css_extraction_hidden_elements.py
et test_retrans_resume_banner_display.py) — aucune dépendance à Node.

Ce fichier verrouille deux choses :
  (a) toute interpolation ${...} dans un template litéral contenant du HTML
      (un `<`) utilisé pour .innerHTML/.innerHTML+=/insertAdjacentHTML doit
      être soit un appel esc(...), soit un appel t("clé") sans second
      argument, soit une entrée documentée de la liste blanche ci-dessous
      (nombre, couleur/flag interne, identifiant interne reconnu sûr) ;
  (b) esc() échappe bien les cinq caractères & < > " ' et traite
      null/undefined comme une chaîne vide.

(La garde markdownToHtml() a été retirée avec l'écran Explorateur
d'ouvertures — issue #531 : cette fonction n'existe plus, l'assistant IA de
l'écran Analyse utilise stripMarkdownForChat(), auto-contenu dans
app_review.js, qui n'a jamais dépendu de markdownToHtml.)

Toute NOUVELLE interpolation ajoutée dans un template HTML qui ne correspond
à aucune de ces règles fera échouer le test : c'est volontaire, elle doit
être enveloppée dans esc() (cas normal) ou, si elle est authentiquement
interne/sûre, ajoutée à la liste blanche ci-dessous avec sa raison.
"""
import re

from nicsoft.tests.js_source import app_scripts_text


# ── (a) Extraction des template litéraux et de leurs interpolations ────────
#
# On parcourt le source caractère par caractère pour repérer les chaînes
# entre backticks (en ignorant backticks dans '...'/"..."/commentaires), en
# suivant la profondeur des accolades à l'intérieur de ${...} (nécessaire
# car un paramètre t("clé", {n: x}) contient lui-même des accolades). On ne
# retient que les templates contenant un "<" (fragments HTML) : les
# ${...} qui construisent un simple texte sans balise (assigné via
# textContent, ou un sélecteur CSS, etc.) sont hors du périmètre de cette
# issue, qui porte sur l'insertion HTML brute.

_REGEX_PRECEDING_RE = re.compile(
    r'(return|typeof|instanceof|in|of|new|delete|void|yield|case)\s*$'
)


def _regex_literal_may_start_here(source, i):
    """Heuristique classique de tokenizer JS pour distinguer un literal
    regex (/.../ ) d'une simple division : on regarde le dernier token
    non-blanc avant le "/". Un "/" précédé d'une parenthèse/virgule/
    opérateur ouvrante ou d'un mot-clé comme "return" démarre un regex ;
    précédé d'un identifiant/nombre/")"/"]" c'est une division.
    Nécessaire ici car app.js contient des literals regex avec des
    guillemets à l'intérieur (ex: /"/g, /'/g dans esc() lui-même), qui
    sans cette heuristique sont pris pour l'ouverture d'une chaîne et
    désynchronisent tout le reste de l'analyse (faux négatifs silencieux).
    """
    j = i - 1
    while j >= 0 and source[j] in " \t":
        j -= 1
    if j < 0:
        return True
    prev = source[j]
    if prev in "([{,;=:!&|?+-*%^~<>":
        return True
    # mot-clé juste avant (return, typeof, case, ...)
    k = j
    while k >= 0 and (source[k].isalnum() or source[k] == "_"):
        k -= 1
    word = source[k + 1:j + 1]
    if word and _REGEX_PRECEDING_RE.search(word):
        return True
    return False


def _skip_regex_literal(source, i):
    """i pointe sur le "/" d'ouverture ; retourne l'offset juste après les
    drapeaux (g, i, m, ...) qui suivent le "/" de fermeture."""
    n = len(source)
    j = i + 1
    in_class = False
    while j < n:
        ch = source[j]
        if ch == "\\":
            j += 2
            continue
        if ch == "[":
            in_class = True
        elif ch == "]":
            in_class = False
        elif ch == "/" and not in_class:
            j += 1
            break
        elif ch == "\n":
            # Pas de regex multi-ligne en JS : si on arrive ici, ce n'était
            # pas un regex (repli : traiter le "/" initial comme un simple
            # caractère pour ne pas avaler toute la ligne).
            return i + 1
        j += 1
    while j < n and source[j].isalpha():
        j += 1
    return j


def _extract_backtick_templates(source):
    templates = []
    i, n = 0, len(source)
    in_line_comment = in_block_comment = in_single = in_double = False
    while i < n:
        c = source[i]
        if in_line_comment:
            if c == "\n":
                in_line_comment = False
            i += 1
            continue
        if in_block_comment:
            if c == "*" and source[i + 1:i + 2] == "/":
                in_block_comment = False
                i += 2
                continue
            i += 1
            continue
        if in_single:
            if c == "\\":
                i += 2
                continue
            if c == "'":
                in_single = False
            i += 1
            continue
        if in_double:
            if c == "\\":
                i += 2
                continue
            if c == '"':
                in_double = False
            i += 1
            continue
        if c == "/" and source[i + 1:i + 2] == "/":
            in_line_comment = True
            i += 2
            continue
        if c == "/" and source[i + 1:i + 2] == "*":
            in_block_comment = True
            i += 2
            continue
        if c == "/" and _regex_literal_may_start_here(source, i):
            new_i = _skip_regex_literal(source, i)
            i = new_i
            continue
        if c == "'":
            in_single = True
            i += 1
            continue
        if c == '"':
            in_double = True
            i += 1
            continue
        if c == "`":
            start = i
            i += 1
            depth = 0
            while i < n:
                ch = source[i]
                if ch == "\\":
                    i += 2
                    continue
                if depth == 0 and ch == "`":
                    i += 1
                    break
                if depth == 0 and ch == "$" and source[i + 1:i + 2] == "{":
                    depth = 1
                    i += 2
                    continue
                if depth > 0:
                    if ch == "{":
                        depth += 1
                    elif ch == "}":
                        depth -= 1
                i += 1
            templates.append((start, source[start:i]))
            continue
        i += 1
    return templates


def _extract_interpolations(template_text):
    """${...} de premier niveau d'un template litéral (backticks inclus)."""
    exprs = []
    i, n = 0, len(template_text)
    while i < n:
        if template_text[i] == "\\":
            i += 2
            continue
        if template_text[i] == "$" and template_text[i + 1:i + 2] == "{":
            j = i + 2
            depth = 1
            start = j
            while j < n and depth > 0:
                ch = template_text[j]
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                elif ch == "`":
                    j += 1
                    while j < n and template_text[j] != "`":
                        if template_text[j] == "\\":
                            j += 1
                        j += 1
                j += 1
            exprs.append(template_text[start:j - 1])
            i = j
            continue
        i += 1
    return exprs


# ── Liste blanche ────────────────────────────────────────────────────────
#
# t("clé", {...}) dont tous les paramètres sont des nombres/longueurs déjà
# calculés côté client (jamais du texte libre) — revus un par un pour
# l'issue #303.
SAFE_T_CALLS = {
    't("common.n_coups", {n: nb})',
    't("exercices.n_lignes", {n: items.length})',
    't("exercices.n_lignes", {n: sousGroupe.items.length})',
    't("exercices.n_ouvertures", {n: totalItems})',
    't("outils.eco_ignorees", {n: data.skipped.length})',
    't("outils.eco_importees", {n: data.imported.length})',
    't("outils.label.nom").trim()',
    't("outils.livre_count", {count: b.count, next: b.next})',
    't("outils.livre_count", {count: data.book_options[0].count, next: data.book_options[0].next})',
    't("outils.n_demi_coups", {n: data.moves.length})',
    't("outils.pgn_import_ok", {n: data.imported, total: data.total})',
    't("outils.wiki_codes_eco", {n: data.total})',
    't("outils.wiki_noms_article", {n: data.with_name})',
    't("outils.wiki_parents", {n: data.with_parent})',
    't("outils.wiki_sauvegarde", {path: esc(data.output)})',
    't("retrans.coups_non_affiches", {n: moves.length - 8})',
    't(nbVariants > 1 ? "exercices.variantes" : "exercices.variante")',
}

# Identifiants/expressions internes revus un par un : jamais de texte libre
# venu du serveur/joueur/PGN, seulement des nombres, couleurs calculées,
# drapeaux booléens ou identifiants déjà restreints à un alphabet sûr.
SAFE_IDENTIFIERS = {
    # Coordonnées/tailles numériques (SVG mini-échiquier, flèches LLM, etc.)
    "x", "y", "sq", "SQ", "SQ*8", "SQ-6", "sq*0.82", "x + sq/2", "y + sq*0.78",
    "bar", "i", "i+1", "moveNum",
    # Courbe des erreurs de la séance de Drill (issue #541, SVG construit à
    # la main dans _exRenderCourbeErreurs) : uniquement des constantes de
    # mise en page (W, H, padL/padR) et des coordonnées/comptes calculés
    # (xAt/yAt, moyenne mobile) à partir de "points" déjà tout numérique
    # (total/wrong/flawless venus du serveur, voir server.py::
    # on_exercice_drill_curve_get) — jamais de texte libre.
    "W", "H", "padL", "W - padR", "padL - 4", "Math.round(f * 100)",
    "gy.toFixed(1)", "(gy + 3).toFixed(1)", "rawPath", "trendPath",
    "xAt(i).toFixed(1)", "yAt(f).toFixed(1)", "xAt(n - 1).toFixed(1)",
    "H - 6", "i + 1", "n",
    # Couleurs/traits calculés à partir de tables internes (jamais de texte)
    "fill", "color", "stroke", "col", "bg",
    # Glyphes/flags internes (toujours une valeur d'un ensemble fixe)
    "sym", "star", "side", "isOpen ? \"▲\" : \"▼\"",
    "isVariant ? \"#1a2a3a\" : \"#e0e0e0\"", "isVariant ? \"cc\" : \"88\"",
    # Flèche plier/déplier d'un groupe « Mes lignes » (issue #439) : booléen
    # interne (_exMeslCollapsed[groupId], jamais du texte externe).
    "collapsed ? \"▸\" : \"▾\"",
    "m.star?700:400", "campIcon", "disabled", "r.doublon ? \"\" : \"\"",
    # Fragments HTML déjà construits en amont à partir de sources sûres
    "badge", "miniBoard", "img", "initInfo", "status", "campLabel", "label",
    "parent",  # déjà esc() en amont (voir _exBuildCard / outils_wiki_done)
    # Nombres reçus du serveur dont le type est garanti numérique (JSON)
    "nbVariants", "m.pct", "r.nb_coups", "data.errors.length",
    # Identifiant interne restreint à [a-z0-9_] par make_unique_id() côté
    # Python (add_ouverture.py / eco_import*.py / import_lignes.py) —
    # jamais de guillemet ni de chevron possible.
    "o.id",
    # groupId = esc-free car construit par un slug restreint à
    # [a-zA-Z0-9_-] (voir exRenderMesLignes) — jamais de texte libre brut.
    "groupId",
    # Enum interne "white"/"black" (jamais de texte libre, cf. add_ouverture.py)
    "r.camp",
    # Tableau figé de lettres, pas de donnée externe
    '"abcdefgh".split("").map(c=>`<span>${c}</span>`).join("")',
    # Table de correspondance interne (clé FEN -> nom de fichier SVG fixe) ;
    # pas de "|| p" de repli donc aucune valeur brute ne peut s'insérer.
    "_EXPLORE_PIECE[p]",
    # Retourne toujours une couleur hex d'une palette interne fixe (jamais
    # le texte du panier lui-même) — voir _basketOptionColor().
    "_basketOptionColor(e.label)",
    # Constante interne "/static/pieces/" (PIECES, table figée des glyphes
    # d'échiquier) — jamais de donnée externe.
    "BASE",
    # Pré-échappés par leur propre déclaration (`const wh = esc(...)`,
    # `const bl = esc(...)` juste au-dessus dans init_hh) — re-échapper au
    # site d'interpolation serait redondant, pas incorrect.
    "wh", "bl",
    # Statistiques Drill/lignes perso (issue #442) : fragments HTML déjà
    # construits en amont via esc(t(...)) dans _exGroupStatsHtml()/
    # exRenderMesLignes()/exRenderBilan() — même principe que badge/
    # miniBoard/status ci-dessus, jamais de texte brut non échappé.
    "groupStatHtml", "statTxt", "statLine", "groupTxt",
    # Bilan condensé par ligne (issue #448) : même principe que groupTxt
    # ci-dessus — esc(t("exercices.ligne.stats", ...)) juste au-dessus dans
    # _exRenderLigneBilan() (app.js).
    "statsTxt",
    # sym[...] || "" : jamais de repli sur la valeur brute (contrairement à
    # PIECES[piece] || piece) donc toujours "" ou un glyphe fixe.
    "wsym", "bsym",
    # Couleur/poids/indice calculés dans renderReview/_laboRenderPgnHistory :
    # littéral hex, résultat de qualiteColor()/qualiteSymbole() (switch à
    # palette figée), chaîne CSS statique, ou index numérique (_idx).
    "colorW", "colorB", "activeW", "activeB", "idxW", "idxB", "cwW", "cwB",
    # Constante numérique locale (taille de case SVG) et timestamp HH:MM:SS
    # généré par Date()/toTimeString() — jamais de texte externe.
    "SZ", "hms",
    # updateMaterial() : symW/symB sont des tables figées {P:'wP',...},
    # p vient des clés fixes de initW/initB ({P,N,B,R,Q}) ; diff est un
    # nombre (différentiel matériel).
    "symW[p]", "symB[p]", "diff", "Math.abs(diff)",
    # Bibliothèque PGN perso : index numérique et compteur numérique reçus
    # du serveur (jamais du texte).
    "g.index", "c.game_count",
    # Index numériques (coup pair/impair *2) du journal PGN Labo.
    "wIdx+1", "bIdx+1",
    # Table de couleurs interne (_COLORS) avec repli sur un littéral figé ;
    # cat est restreint à coups/alertes/analyse/config (voir _journalFiltres).
    '_COLORS[cat] || "#aaa"',
    # _lichessFormatClock() (issue #309) : mm/ss sont des entiers calculés
    # par Math.floor/modulo à partir d'une durée en ms reçue de Lichess —
    # jamais du texte libre.
    "mm", "ss",
    # _retransRenderHistory() (issue #401, point 2) : _retransStartFullmove
    # est le numéro de coup du FEN de départ (entier, chess.js), i un index
    # de boucle — jamais du texte externe.
    "_retransStartFullmove + i",
    # Temps restant par coup (issue #428, point 2) : _retransMoveClkCell()
    # échappe déjà elle-même san (esc) et les textes i18n (esc(t(...))) ;
    # son retour est donc un fragment HTML déjà sûr, comme "badge"/
    # "miniBoard" ci-dessus. "idx" (à l'intérieur de cette même fonction)
    # est l'index de demi-coup reçu en paramètre — toujours un entier de
    # boucle, jamais du texte externe.
    "_retransMoveClkCell(w, wIdx)", "_retransMoveClkCell(b, bIdx)", "idx",
    # Pendule impossible signalée (issue #433) : badgeClass vaut toujours
    # l'un des deux littéraux fixes "retrans-clk-badge"/"retrans-clk-badge
    # retrans-clk-badge-warn" (ternaire sur un booléen interne juste
    # au-dessus) — jamais de texte externe.
    "badgeClass",
    # Minutes ajoutées par un arbitre, par coup (issue #434, point 2) :
    # _retransMoveArbCell() échappe déjà elle-même ses textes i18n
    # (esc(t(...))) ; son retour est donc un fragment HTML déjà sûr, comme
    # _retransMoveClkCell() ci-dessus. known.minutes est l'entier déjà
    # validé par parse_bonus_minutes() côté serveur (jamais un texte libre,
    # voir retranscription_arbiter_set/_retransArbValues).
    "_retransMoveArbCell(wIdx)", "_retransMoveArbCell(bIdx)", "known.minutes",
    # Sous-groupes "Mes lignes" (issue #517) : subId = `${groupId}-sg${idx}`
    # (groupId déjà un slug whitelisté ci-dessus, idx un index numérique de
    # boucle) — jamais de texte libre, même principe que groupId. subAttr
    # vaut soit "" soit ` data-subgroup="${subId}"` (fragment d'attribut
    # construit à partir de ce même subId). onchangeChain est un appel JS
    # fixe construit à partir de subId/groupId (deux slugs), jamais du
    # texte externe — voir _exBuildLigneCard()/_exBuildSousGroupeBlock()
    # (app_exercices.js).
    "subId", "subAttr", "onchangeChain",
}

# Liste blanche PROPRE aux puits directs .innerHTML/.insertAdjacentHTML
# (issue #566 : contrairement à SAFE_IDENTIFIERS, qui vaut pour N'IMPORTE
# QUELLE interpolation ${...} d'un gabarit, ces entrées ne sont vérifiées
# que pour une expression affectée ENTIÈREMENT à .innerHTML (ou passée
# telle quelle à insertAdjacentHTML), jamais pour un simple ${...}) —
# variable locale déjà entièrement construite par des gabarits à backticks
# eux-mêmes validés ailleurs dans ce fichier, ou contenu relu depuis le DOM
# (jamais une source externe neuve). Revue une par une, avec sa raison.
SAFE_INNERHTML_EXPRS = {
    # _exRenderCourbeErreurs() (app_exercices.js) : svg est construit pièce
    # par pièce par des gabarits à backticks n'utilisant que des nombres/
    # coordonnées déjà dans SAFE_IDENTIFIERS (W, H, padL, xAt(i).toFixed(1),
    # etc.) — jamais de texte externe.
    "svg",
    # exSetInstructions(msg)/exSetFeedback(msg, ...) (app_exercices.js) :
    # msg est un PARAMÈTRE, pas une variable locale — tous ses appelants
    # (grep `exSetInstructions(`) passent soit un t("clé") nu, soit un
    # gabarit à backticks déjà esc()-échappé, soit `instr` (voir ci-dessous).
    # outils_pgn_import_result/résultats Polyglot (app_outils.js) : msg
    # local, construit uniquement depuis des gabarits à backticks
    # esc()-échappés dans la même fonction.
    "msg",
    # Très nombreuses fonctions de rendu (renderHistory/_renderHistory,
    # _retransRenderHistory, retransSaveContinue, _outilsPgnRenderPreview,
    # _exRenderLigneBilan, etc.) : `html` y est TOUJOURS une variable
    # locale accumulée exclusivement via des gabarits à backticks déjà
    # validés par test_toute_interpolation_html_est_echappee_ou_whitelistee
    # ci-dessus (jamais une concaténation brute non revue) — revérifié
    # fonction par fonction pour l'issue #566.
    "html",
    # exercice_end_of_line (app_exercices.js) : instr = t("...") + "<br>" +
    # t("...") puis instr += _exBilanLigneHtml(data.bilan) — deux t() nus
    # (clé littérale) et un appel déjà esc()-échappé en interne, jamais de
    # texte externe brut.
    "instr",
    # finaleOuvrirAideAides() (app_finales.js, issue #525) : contenu =
    # "<ul>" + items.map(...).join("") + "</ul>" — items est une liste
    # FIGÉE de clés i18n (voir la fonction), chaque entrée du map() étant
    # elle-même "<li>" + esc(t(labelKey)) + ... + "</li>" (esc() sur
    # chaque t()) — jamais de texte externe.
    "contenu",
    # finaleFlipBoard()/laboFlipBoard() (app_finales.js/app_labo.js,
    # retournement d'affichage #522) : s.html est une RELECTURE de
    # sq.innerHTML capturée dans LA MÊME fonction juste avant de
    # reconstruire le plateau (snapshot/restauration) — jamais un contenu
    # neuf, seulement ce que la case affichait déjà (déjà passé par
    # PIECES[piece]||esc(piece) lors de sa pose initiale).
    "s.html",
    # Rendu de case d'échiquier en mode "affichage seul" (PIECES = table
    # figée lettre FEN -> glyphe, voir _EXPLORE_PIECE dans SAFE_IDENTIFIERS
    # pour le même principe) : repli esc(piece)/"" si la lettre FEN est
    # absente de la table — jamais le fragment HTML construit à partir
    # d'une donnée externe. Motif identique répété tel quel dans
    # app.js/app_exercices.js/app_finales.js/app_finale_np.js/app_labo.js/
    # app_lichess_puzzles.js/app_mes_puzzles(_jouer).js/app_retranscription.js
    # (jamais de gabarit à backticks à ce point d'affectation, donc jamais
    # vu par le garde-fou (a) avant l'issue #566).
    'piece ? (PIECES[piece] || esc(piece)) : ""',
    # app_position_editor.js (éditeur de position, ligne "sq.innerHTML = ...")
    # : même motif, sans repli esc() car le repli "" ne rend jamais la
    # lettre FEN elle-même (rien n'est affiché si la table ne connaît pas
    # la pièce).
    'piece ? (PIECES[piece] || "") : ""',
    # app_position_editor.js (_peBuildPalette, palette de pièces de
    # l'éditeur) : p provient de "KQRBNPkqrbnp".split("").forEach(p => ...)
    # — alphabet FIGÉ de 12 lettres, jamais une donnée externe ; PIECES[p]
    # est la même table figée que ci-dessus.
    "PIECES[p] || p",
    # updateMaterial() (app.js) : topHtml/botHtml sont des variables
    # locales accumulées uniquement via des gabarits à backticks déjà
    # validés (symW[p]/symB[p]/diff/Math.abs(diff), tous dans
    # SAFE_IDENTIFIERS) ; le repli "&nbsp;" est un littéral HTML statique
    # affiché quand aucune pièce n'a été capturée.
    "botHtml || '&nbsp;'",
    "topHtml || '&nbsp;'",
    # i18n.js::applyToDOM() : mécanisme `data-i18n-html` documenté dans
    # CLAUDE.md — la clé (el.dataset.i18nHtml) est un attribut HTML écrit
    # par le développeur dans les gabarits (jamais une donnée externe), et
    # t(clé) ne renvoie qu'une valeur des fichiers de traduction
    # fr.json/en.json/de.json (développeur, jamais le joueur/serveur).
    "t(el.dataset.i18nHtml)",
    # _exBilanPeriodeHtml(data.reset_at)/_exMiniBoardSvg(err.path_uci)
    # (app_exercices.js) : fonctions qui construisent TOUJOURS leur retour
    # à partir de gabarits à backticks esc()-échappés (mêmes fonctions que
    # pour "html"/"svg" ci-dessus, revues une à une) — jamais leur argument
    # renvoyé tel quel.
    "_exBilanPeriodeHtml(data.reset_at)",
    "_exMiniBoardSvg(err.path_uci)",
    # finaleRecettesResultat (app_finales.js) : lignes est un tableau dont
    # CHAQUE élément est poussé via esc(t(...)) (voir la fonction) — jamais
    # de texte brut ; "<br>" est un séparateur littéral statique.
    'lignes.join("<br>")',
}

# Préfixes d'appel équivalents à esc( : _pgnLibEsc délègue littéralement à
# esc() (voir app.js) ; qualiteColor/qualiteSymbole sont des switch/default
# qui ne retournent JAMAIS leur argument tel quel (palette/glyphes figés),
# donc sûrs même si leur paramètre est une donnée externe.
_ESC_EQUIVALENT_PREFIXES = ("esc(", "_pgnLibEsc(", "qualiteColor(", "qualiteSymbole(")

_BARE_T_RE = re.compile(r'^t\(\s*(["\'])[\w.]+\1\s*\)$')
_ESC_FALLBACK_RE = re.compile(r'^(esc|_pgnLibEsc)\(.*\)\s*\|\|\s*(".*"|\'.*\')$')
_T_WITH_VARS_RE = re.compile(r'^t\(\s*(["\'])[\w.]+\1\s*,\s*(\{.*\})\s*\)$', re.S)


def _is_single_string_literal(expr):
    """True seulement si `expr` est UN SEUL littéral '...'/"..." (rien
    avant son guillemet ouvrant, rien après son guillemet fermant non
    échappé) — PAS un `^(".*"|'.*')$` naïf (issue #566) : ce dernier
    matche aussi bien "<div>" + nom + "</div>" (guillemet ouvrant du
    premier littéral ... guillemet fermant du dernier, ".*" greedy avalant
    la concaténation ENTIÈRE au milieu) que "x" tout seul — un faux
    négatif qui aurait laissé passer n'importe quelle variable externe non
    échappée insérée par concaténation, tant que la chaîne commence et finit
    par un guillemet."""
    if len(expr) < 2:
        return False
    quote = expr[0]
    if quote not in ("'", '"'):
        return False
    i, n = 1, len(expr)
    while i < n:
        c = expr[i]
        if c == "\\":
            i += 2
            continue
        if c == quote:
            return i == n - 1
        i += 1
    return False


def _split_ternary(expr):
    """Repère le PREMIER "?" de premier niveau (pas "?." ni dans une sous-
    expression entre parenthèses/accolades/crochets/guillemets) et le ":"
    de premier niveau qui le referme. Retourne (cond, vrai, faux) ou None."""
    depth, i, n = 0, 0, len(expr)
    in_single = in_double = False
    q_pos = None
    while i < n:
        c = expr[i]
        if in_single:
            if c == "\\":
                i += 2
                continue
            if c == "'":
                in_single = False
            i += 1
            continue
        if in_double:
            if c == "\\":
                i += 2
                continue
            if c == '"':
                in_double = False
            i += 1
            continue
        if c == "'":
            in_single = True
        elif c == '"':
            in_double = True
        elif c in "([{":
            depth += 1
        elif c in ")}]":
            depth -= 1
        elif c == "?" and expr[i + 1:i + 2] != "." and depth == 0 and q_pos is None:
            q_pos = i
        elif c == ":" and depth == 0 and q_pos is not None:
            return expr[:q_pos], expr[q_pos + 1:i], expr[i + 1:]
        i += 1
    return None


def _split_top_level(s, sep):
    """Découpe s sur sep en ignorant les occurrences imbriquées dans
    (), {}, [] ou une chaîne '...'/"...". """
    parts, depth, buf, i, n = [], 0, [], 0, len(s)
    in_single = in_double = False
    while i < n:
        c = s[i]
        if in_single:
            buf.append(c)
            if c == "\\":
                i += 1
                if i < n:
                    buf.append(s[i])
            elif c == "'":
                in_single = False
            i += 1
            continue
        if in_double:
            buf.append(c)
            if c == "\\":
                i += 1
                if i < n:
                    buf.append(s[i])
            elif c == '"':
                in_double = False
            i += 1
            continue
        if c == "'":
            in_single = True
        elif c == '"':
            in_double = True
        elif c in "({[":
            depth += 1
        elif c in ")}]":
            depth -= 1
        elif c == sep and depth == 0:
            parts.append("".join(buf))
            buf = []
            i += 1
            continue
        buf.append(c)
        i += 1
    parts.append("".join(buf))
    return parts


def _is_safe_t_object_literal(obj_literal, _depth):
    """{n: x, path: esc(y)} : chaque valeur doit être elle-même sûre."""
    inner = obj_literal.strip()
    if not (inner.startswith("{") and inner.endswith("}")):
        return False
    inner = inner[1:-1]
    if not inner.strip():
        return True
    for pair in _split_top_level(inner, ","):
        if not pair.strip():
            continue
        key_value = _split_top_level(pair, ":")
        if len(key_value) < 2:
            return False
        value = ":".join(key_value[1:])
        if not _is_safe(value, _depth + 1):
            return False
    return True


def _is_safe(expr, _depth=0):
    expr = expr.strip()
    if any(expr.startswith(p) and expr.endswith(")") for p in _ESC_EQUIVALENT_PREFIXES):
        return True
    if _ESC_FALLBACK_RE.match(expr):
        return True
    if _BARE_T_RE.match(expr):
        return True
    if _is_single_string_literal(expr):
        return True
    if expr in SAFE_T_CALLS or expr in SAFE_IDENTIFIERS or expr in SAFE_INNERHTML_EXPRS:
        return True
    if _depth >= 4:
        return False
    m = _T_WITH_VARS_RE.match(expr)
    if m and _is_safe_t_object_literal(m.group(2), _depth):
        return True
    ternary = _split_ternary(expr)
    if ternary:
        _, vrai, faux = ternary
        if _is_safe(vrai, _depth + 1) and _is_safe(faux, _depth + 1):
            return True
    if "+" in expr:
        parts = _split_top_level(expr, "+")
        if len(parts) > 1 and all(_is_safe(p, _depth + 1) for p in parts):
            return True
    if "`" in expr:
        # Template litéral imbriqué (ex: dans une branche de ternaire déjà
        # traitée ci-dessus, ou isolé) : valider récursivement ses propres
        # interpolations plutôt que le texte brut de l'expression entière.
        nested = _extract_backtick_templates(expr)
        if nested:
            return all(
                _is_safe(sub, _depth + 1)
                for _, txt in nested
                for sub in _extract_interpolations(txt)
            )
    return False


def _unsafe_interpolations():
    source = app_scripts_text()
    templates = _extract_backtick_templates(source)
    html_templates = [(start, txt) for start, txt in templates if "<" in txt]
    unsafe = []
    for start, txt in html_templates:
        lineno = source.count("\n", 0, start) + 1
        for expr in _extract_interpolations(txt):
            if not _is_safe(expr):
                unsafe.append((lineno, expr.strip()))
    return unsafe


# ── (c) Puits .innerHTML/.insertAdjacentHTML : concaténation et variable ───
# relue ensuite (issue #566) — (a) ci-dessus ne voit QUE les ${...} d'un
# gabarit à backticks ; il manque donc (1) une concaténation par guillemets
# simples/doubles ("<div>" + x + "</div>") et (2) un identifiant nu (ou un
# appel de fonction) réaffecté ENTIER à .innerHTML sans passer par aucun
# gabarit au point d'affectation (ex. `el.innerHTML = html;`, `html` ayant
# été construit plus haut). On cherche ici directement les puits connus
# (.innerHTML =, .innerHTML +=, insertAdjacentHTML(pos, ...)) et on
# applique _is_safe() à l'expression entière qui leur est affectée —
# _is_safe() sait déjà découper une concaténation ("+" de premier niveau)
# et redescendre dans un gabarit à backticks imbriqué ; il ne manquait que
# la liste SAFE_INNERHTML_EXPRS ci-dessus pour les identifiants/appels nus.

_SINK_TRIGGER_RE = re.compile(
    r"\.innerHTML\s*(?:\+=|=(?!=))\s*"
    r"|\.insertAdjacentHTML\(\s*[^,]*?,\s*"
)


def _find_expr_end(source, start):
    """À partir de `start` (début d'une expression JS), avance jusqu'à sa
    fin naturelle : le premier ';' rencontré à la même profondeur de
    parenthèses/crochets/accolades qu'au départ, ou le caractère fermant
    qui ramènerait cette profondeur sous son niveau de départ (cas d'une
    expression qui est un ARGUMENT sans point-virgule propre, ex. le 2e
    argument d'insertAdjacentHTML(pos, EXPR)). Mêmes règles de saut
    (commentaires/chaînes/regex/gabarit à backticks, consommé comme bloc
    opaque) que `_extract_backtick_templates` ci-dessus."""
    n = len(source)
    i = start
    depth = 0
    in_single = in_double = in_line_comment = in_block_comment = False
    while i < n:
        c = source[i]
        if in_line_comment:
            if c == "\n":
                in_line_comment = False
            i += 1
            continue
        if in_block_comment:
            if c == "*" and source[i + 1:i + 2] == "/":
                in_block_comment = False
                i += 2
                continue
            i += 1
            continue
        if in_single:
            if c == "\\":
                i += 2
                continue
            if c == "'":
                in_single = False
            i += 1
            continue
        if in_double:
            if c == "\\":
                i += 2
                continue
            if c == '"':
                in_double = False
            i += 1
            continue
        if c == "/" and source[i + 1:i + 2] == "/":
            in_line_comment = True
            i += 2
            continue
        if c == "/" and source[i + 1:i + 2] == "*":
            in_block_comment = True
            i += 2
            continue
        if c == "/" and _regex_literal_may_start_here(source, i):
            i = _skip_regex_literal(source, i)
            continue
        if c == "'":
            in_single = True
            i += 1
            continue
        if c == '"':
            in_double = True
            i += 1
            continue
        if c == "`":
            j = i + 1
            tdepth = 0
            while j < n:
                ch = source[j]
                if ch == "\\":
                    j += 2
                    continue
                if tdepth == 0 and ch == "`":
                    j += 1
                    break
                if tdepth == 0 and ch == "$" and source[j + 1:j + 2] == "{":
                    tdepth = 1
                    j += 2
                    continue
                if tdepth > 0:
                    if ch == "{":
                        tdepth += 1
                    elif ch == "}":
                        tdepth -= 1
                j += 1
            i = j
            continue
        if c in "([{":
            depth += 1
            i += 1
            continue
        if c in ")]}":
            if depth == 0:
                return i
            depth -= 1
            i += 1
            continue
        if c == ";" and depth == 0:
            return i
        i += 1
    return n


def _extract_sink_exprs(source):
    """(start, texte) de l'expression affectée à chaque puits .innerHTML/
    .innerHTML +=/insertAdjacentHTML(pos, ...) trouvé dans `source` — sous
    quelque forme que ce soit (gabarit à backticks, concaténation par
    guillemets, identifiant nu, appel de fonction) : _is_safe() tranche
    pour toutes, de façon uniforme."""
    exprs = []
    for m in _SINK_TRIGGER_RE.finditer(source):
        start = m.end()
        end = _find_expr_end(source, start)
        exprs.append((start, source[start:end]))
    return exprs


def _unsafe_sink_exprs():
    source = app_scripts_text()
    unsafe = []
    for start, expr in _extract_sink_exprs(source):
        if not _is_safe(expr):
            lineno = source.count("\n", 0, start) + 1
            unsafe.append((lineno, expr.strip()))
    return unsafe


def test_toute_interpolation_html_est_echappee_ou_whitelistee():
    unsafe = _unsafe_interpolations()
    assert not unsafe, (
        "app.js : interpolation(s) ${...} non échappée(s) dans un template "
        "HTML (ni esc(...), ni t(\"clé\") sans paramètre externe, ni entrée "
        "documentée de SAFE_T_CALLS/SAFE_IDENTIFIERS) :\n"
        + "\n".join(f"  app.js:{ln} -> {e}" for ln, e in unsafe)
        + "\nSi le texte vient de l'extérieur (serveur/joueur/PGN/LLM), "
          "enveloppe-le dans esc(...). S'il est authentiquement interne, "
          "ajoute-le à SAFE_IDENTIFIERS/SAFE_T_CALLS avec sa raison."
    )


def test_toute_affectation_innerhtml_est_echappee_ou_whitelistee():
    """Issue #566 : contrairement au test précédent (limité aux ${...} de
    gabarits à backticks), celui-ci couvre DIRECTEMENT les puits .innerHTML/
    .innerHTML +=/insertAdjacentHTML(...) quelle que soit la forme de
    l'expression qui leur est affectée — concaténation par guillemets
    simples/doubles, identifiant nu ou appel de fonction réaffecté sans
    passer par aucun gabarit au point d'affectation."""
    unsafe = _unsafe_sink_exprs()
    assert not unsafe, (
        "app.js : affectation(s) à .innerHTML/.insertAdjacentHTML non "
        "échappée(s) — ni un gabarit à backticks déjà validé ci-dessus, ni "
        "esc(...), ni t(\"clé\") sans paramètre externe, ni une entrée "
        "documentée de SAFE_INNERHTML_EXPRS (construction par "
        "concaténation ou variable/appel réaffecté tel quel, revue au cas "
        "par cas) :\n"
        + "\n".join(f"  app.js:{ln} -> {e}" for ln, e in unsafe)
        + "\nSi le texte vient de l'extérieur, enveloppe-le dans esc(...). "
          "S'il est authentiquement interne (déjà construit à partir de "
          "gabarits validés ailleurs, ou relu depuis le DOM), ajoute-le à "
          "SAFE_INNERHTML_EXPRS avec sa raison."
    )


# ── (b2) Garde-fous directs des helpers de (c) : catch/laisse passer ───────
# Tests sur des extraits JS SYNTHÉTIQUES (pas le vrai app.js) : ils
# démontrent que le garde-fou (1) attrape bien un oubli d'échappement,
# aussi bien par concaténation que par variable relue plus loin, et (2)
# laisse passer l'équivalent correctement échappé/whitelisté — exigé par
# l'issue #566 ("montrer qu'il attrape un oubli et laisse passer le code
# correct").

def test_concatenation_non_echappee_est_detectee():
    source = (
        'function f(nom) {\n'
        '  el.innerHTML = "<div>" + nom + "</div>";\n'
        '}\n'
    )
    exprs = [e for _, e in _extract_sink_exprs(source)]
    assert exprs == ['"<div>" + nom + "</div>"']
    assert not _is_safe(exprs[0]), (
        "une concaténation par guillemets avec une variable externe non "
        "échappée (nom) doit être détectée comme non sûre"
    )


def test_concatenation_echappee_est_acceptee():
    source = (
        'function f(nom) {\n'
        '  el.innerHTML = "<div>" + esc(nom) + "</div>";\n'
        '}\n'
    )
    exprs = [e for _, e in _extract_sink_exprs(source)]
    assert exprs == ['"<div>" + esc(nom) + "</div>"']
    assert _is_safe(exprs[0]), (
        "une concaténation par guillemets dont la seule variable externe "
        "est enveloppée dans esc(...) doit être acceptée"
    )


def test_variable_non_whitelistee_reaffectee_a_innerhtml_est_detectee():
    source = (
        'function f() {\n'
        '  let rawHtml = "<b>" + data.nom + "</b>";\n'
        '  el.innerHTML = rawHtml;\n'
        '}\n'
    )
    exprs = [e for _, e in _extract_sink_exprs(source)]
    assert exprs == ["rawHtml"]
    assert not _is_safe(exprs[0]), (
        "un identifiant nu non documenté dans SAFE_INNERHTML_EXPRS, "
        "réaffecté tel quel à .innerHTML, doit être détecté comme non sûr "
        "même si aucun gabarit à backticks n'apparaît au point d'affectation"
    )


def test_variable_whitelistee_reaffectee_a_innerhtml_est_acceptee():
    source = (
        'function f() {\n'
        '  let html = `<b>${esc(data.nom)}</b>`;\n'
        '  el.innerHTML = html;\n'
        '}\n'
    )
    exprs = [e for _, e in _extract_sink_exprs(source)]
    assert exprs == ["html"]
    assert _is_safe(exprs[0]), (
        '"html" est dans SAFE_INNERHTML_EXPRS (construction via gabarit à '
        "backticks déjà esc()-échappé, même principe que les fonctions "
        "réelles d'app.js) : doit être accepté"
    )


def test_insert_adjacent_html_non_echappe_est_detecte():
    source = (
        'function f(msgBrut) {\n'
        '  el.insertAdjacentHTML("beforeend", "<p>" + msgBrut + "</p>");\n'
        '}\n'
    )
    exprs = [e for _, e in _extract_sink_exprs(source)]
    assert exprs == ['"<p>" + msgBrut + "</p>"']
    assert not _is_safe(exprs[0])


# ── (b) esc() échappe les cinq caractères et traite null/undefined ────────

def test_esc_echappe_les_cinq_caracteres_et_gere_null_undefined():
    source = app_scripts_text()
    m = re.search(r"function esc\(str\)\s*\{(.*?)\n\}", source, re.S)
    assert m, "app.js : fonction esc(str) introuvable"
    body = m.group(1)
    for char, pattern in [
        ("&", r"replace\(/&/g"),
        ("<", r"replace\(/</g\s*,\s*\"&lt;\"\)|replace\(/</g"),
        (">", r"replace\(/>/g"),
        ('"', r'replace\(/"/g'),
        ("'", r"replace\(/'/g"),
    ]:
        assert re.search(pattern, body), f"esc() n'échappe pas le caractère {char!r}"
    assert re.search(r"(===|==)\s*null", body) or "undefined" in body, (
        "esc() ne semble pas traiter explicitement null/undefined"
    )


def test_esc_retourne_chaine_vide_pour_null_et_undefined():
    """Double vérification par analyse du corps : esc(null) et
    esc(undefined) doivent toutes deux produire une chaîne vide, pas
    'null'/'undefined' littéral."""
    source = app_scripts_text()
    m = re.search(r"function esc\(str\)\s*\{(.*?)\n\}", source, re.S)
    assert m
    body = m.group(1)
    assert re.search(r"str\s*===\s*null\s*\|\|\s*str\s*===\s*undefined", body), (
        "esc() doit tester explicitement str === null || str === undefined "
        "et retourner \"\" dans ce cas (pas de coercition implicite qui "
        "produirait les chaînes 'null'/'undefined')"
    )
