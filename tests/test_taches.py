import commun  # noqa: F401  (chemin du projet)
from pipeline import taches as T

messages = []
T.envoyer = lambda m: messages.append("HEARTBEAT " + m)
T.alerter = lambda m: messages.append("ALERTE " + m.splitlines()[0])
T.collecter = lambda: [1] * 13
T.enregistrer = lambda a: 2
T.completer_textes = lambda: (2, 0)
T.noter_articles_en_attente = lambda: (2, [])

T.executer("matin", forcer=True)
assert messages == ["HEARTBEAT 💓 Collecte et notation : OK. 2 nouvel(s) article(s) sur 13 actus du flux, 2 texte(s) complet(s), 2 noté(s)."], messages
print("1. tout va bien : un heartbeat")

messages.clear()
T.completer_textes = lambda: (1, 1)
T.noter_articles_en_attente = lambda: (0, ["Article X : refus du modèle"])
T.executer("matin", forcer=True)
assert [m.split()[0] for m in messages] == ["ALERTE", "ALERTE", "HEARTBEAT"], messages
print("2. pages illisibles et notation en échec : 2 alertes puis le heartbeat")

messages.clear()
def plante():
    raise OSError("HTTP 403 du flux RSS")
T.collecter = plante
try:
    T.executer("matin", forcer=True)
    raise AssertionError("aurait dû lever")
except OSError:
    pass
assert messages == ["ALERTE Collecte et notation : la tâche a planté (OSError : HTTP 403 du flux RSS)."], messages
print("3. plantage : une alerte, pas de heartbeat")

messages.clear()
heure_actuelle = T.datetime.now(T.FUSEAU).hour
T.TACHES["publication"] = (lambda: "x", "Publication", (heure_actuelle + 1) % 24)
T.executer("publication")
assert messages == [], messages
print("4. hors de son heure de Paris : rien ne s'exécute, aucun message")
print("Heartbeat : OK")
