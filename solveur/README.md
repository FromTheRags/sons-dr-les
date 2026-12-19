# Solveur de Sons Drôles

`solve.py` résout les niveaux du jeu **à l'oreille**, comme un joueur : il ne lit ni le code ni les fichiers du jeu. Il sert à vérifier qu'une version du jeu reste jouable, c'est-à-dire que la séquence cible s'entend bien et que chaque case produit un son reconnaissable.

Pour chaque niveau, il :
1. écoute la séquence cible jouée au début du niveau ;
2. clique chaque case, puis la reclique pour annuler, afin d'entendre son son ;
3. associe chaque son de la séquence à une case en comparant les enregistrements ;
4. clique les cases dans cet ordre et vérifie à l'écran que la manche est gagnée dès le premier essai.

Les niveaux 1 à 4 sont joués dans l'ordre, ce qui débloque le **Mode Extrême** (niveau 5), résolu ensuite.

## Utilisation

Windows uniquement, Python 3 sans dépendance externe. Fonctionne avec les deux versions du jeu : SDL 3 (`SDL3.dll`) et SDL 1.2 (`SDL.dll`).

```powershell
python solveur\solve.py "C:\chemin\vers\sons-droles.exe"
```

Options :
- `--levels 1 2 3` : niveaux à résoudre, dans l'ordre (par défaut `1 2 3 4 5`). Le niveau 5 n'est accessible qu'après les niveaux 1 à 4.
- `--out DOSSIER` : dossier où sont enregistrées une capture d'écran de fin de chaque niveau (`niveau_N.bmp`) et tout l'audio du jeu (`audio.raw`). Par défaut, un dossier temporaire.
- `--verbose` : affiche les instants détectés et la matrice de ressemblance entre sons de la séquence et cases.

Le code de sortie vaut 0 si tous les niveaux demandés sont résolus.

> [!WARNING]
> Pendant la partie, environ 2 minutes, le solveur **déplace le curseur** et clique dans la fenêtre du jeu, qu'il place au premier plan. Ne touchez pas la souris pendant ce temps. Le curseur est remis à sa place à la fin.

Votre progression (`%APPDATA%\FromTheRags\sons-droles\log.data`) est sauvegardée avant la partie et restaurée après.

## Fonctionnement

- **Écoute** : le jeu est lancé avec le pilote audio `disk` de SDL (`SDL_AUDIO_DRIVER` / `SDL_AUDIODRIVER`). Il écrit tout ce qu'il joue dans un tube nommé Windows, lu en direct par le solveur. La quantité d'audio reçue sert d'horloge pour savoir quel son suit quel clic. On n'entend donc rien pendant le test.
- **Séquence** : les 8 sons sont joués à intervalle régulier. Le solveur cherche la grille de 8 instants régulièrement espacés qui coïncide le mieux avec les attaques sonores. C'est plus fiable que de prendre les 8 attaques les plus fortes, car certains bruitages ont une double attaque.
- **Empreinte** : énergie de chaque son dans 84 bandes de fréquence (environ un demi-ton chacune, de 80 Hz à 10 kHz), mesurée sur 3 tranches successives des 0,35 premières secondes. Les tranches permettent de distinguer, par exemple, un glissando montant d'un descendant. FFT écrite en Python pur.
- **Association** : corrélation entre empreintes, puis choix de l'ordre des cases qui maximise la ressemblance totale parmi les 8! possibilités.
- **Vérification** : capture de la fenêtre. La fenêtre « VICTOIRE ! » (boutons OUI vert et NON rouge) n'apparaît dès le premier essai qu'en cas de victoire.
- **Clics** : vrais clics souris (`SetCursorPos` + `mouse_event`), car SDL 3 ignore les clics simulés par messages Windows. Les coordonnées sont calculées dans le mode DPI de la fenêtre du jeu, ce qui les garde justes avec une mise à l'échelle Windows de 125 % ou plus.

## Lire le résultat

Pour chaque niveau, le solveur affiche :
- **ressemblance avec la case choisie** : proche de 1 quand le son entendu dans la séquence est bien celui de la case ;
- **écart avec la 2e case la plus proche** : plus il est grand, moins il y a de risque de confusion ;
- **ressemblance maximale entre deux cases différentes** : une valeur proche de 1 signale deux sons difficiles à distinguer, même pour un joueur.
