"""Porta sul sito l'elenco dei prodotti preparato dal gestionale.

Uso:  python3 -I aggiorna_shop.py <file con il documento shop-pub> <cartella del sito> [<file con le foto sue>]

Scrive shop/prodotti.json solo con i campi previsti qui sotto: nomi, prezzi di vendita, provenienza, foto e scheda del catalogo, dove si ritira.
Le foto fatte dal pescivendolo (foto/mia-….webp) arrivano dal terzo file; quelle che non servono più si tolgono.
Tutto il resto viene scartato. Risponde con una riga: UGUALE, CAMBIATO <k> <agg>, oppure ERRORE <motivo>.
"""
import base64, glob, json, os, re, sys
from datetime import datetime

GRUPPI = {'Ostriche', 'Molluschi', 'Crostacei', 'Pesce', 'Conserve'}
FOTO = re.compile(r'foto/[a-z0-9-]+\.webp')
MIA = re.compile(r'mia-[a-z0-9]{3,20}')
SCHEDA = re.compile(r'[a-z0-9-]{3,40}')
DISEGNO = re.compile(r"data:image/svg\+xml,[A-Za-z0-9%._~!*'()-]+")
GIORNO = re.compile(r'\d{4}-\d\d-\d\d')
ORA = re.compile(r'([01]\d|2[0-3]):[0-5]\d')
PUNTO = re.compile(r'(\d{2}\.\d{6}),(\d{1,2}\.\d{6})')


def errore(testo):
    print('ERRORE', testo)
    sys.exit(1)


def leggi(percorso):
    for riga in open(percorso, encoding='utf-8'):
        riga = riga.strip()
        if not riga.startswith('{'):
            continue
        try:
            x = json.loads(riga)
        except ValueError:
            continue
        x = x.get('data', x)
        if isinstance(x, dict) and x.get('t') == 'shoppub':
            return x
    errore('nel file non c\'è il documento shop-pub')


def foto_sue(percorso, cartella, chieste):
    """copia nel sito le foto del pescivendolo che l'elenco usa e che mancano; dice se ha scritto qualcosa"""
    fatto = False
    for riga in open(percorso, encoding='utf-8'):
        try:
            x = json.loads(riga)
        except ValueError:
            continue
        nome = str(x.get('id', '')).split('/')[-1]
        dati = x.get('data')
        if not MIA.fullmatch(nome) or 'foto/' + nome + '.webp' not in chieste or not isinstance(dati, dict) or dati.get('t') != 'shopfoto':
            continue
        try:
            b = base64.b64decode(str(dati.get('b', '')), validate=True)
        except ValueError:
            continue
        dove = os.path.join(cartella, 'shop', 'foto', nome + '.webp')
        if b[:4] == b'RIFF' and b[8:12] == b'WEBP' and len(b) <= 160000 and not os.path.exists(dove):
            with open(dove, 'wb') as f:
                f.write(b)
            fatto = True
    return fatto


def testo(v, lungo):
    return re.sub(r'\s+', ' ', str(v or '')).strip()[:lungo]


def dove(d):
    """il posto del ritiro e il punto sulla mappa, se ci sono"""
    x, m = {}, PUNTO.fullmatch(str(d.get('punto') or ''))
    if testo(d.get('posto'), 80):
        x['posto'] = testo(d.get('posto'), 80)
    if m and 35 < float(m[1]) < 48 and 6 < float(m[2]) < 19:
        x['punto'] = m[0]
    return x


def prodotto(p, cartella):
    k, n, u, g, f = str(p.get('k', '')), testo(p.get('n'), 80), p.get('u'), p.get('g'), str(p.get('f', ''))
    if not re.fullmatch(r'[a-zA-Z0-9-]{3,40}', k) or not n or u not in ('kg', 'pz', 'cf') or g not in GRUPPI:
        return None
    if FOTO.fullmatch(f):
        # se la foto di un'ostrica non è sul sito, al suo posto c'è una foto d'esempio
        if f.startswith('foto/cat-') and not os.path.exists(os.path.join(cartella, 'shop', f)):
            f = 'foto/ostrea-edulis.webp' if 'edulis' in str(p.get('s')) else 'foto/crassostrea-gigas.webp'
        if not os.path.exists(os.path.join(cartella, 'shop', f)):
            f = ''
    elif not DISEGNO.fullmatch(f) or len(f) > 6000:
        f = ''
    x = {'k': k, 'n': n, 'g': g, 's': testo(p.get('s'), 80), 'u': u, 'o': testo(p.get('o'), 120), 'f': f, 'b': 1 if p.get('b') else 0}
    if SCHEDA.fullmatch(str(p.get('c') or '')):
        x['c'] = p['c']
    prezzo = p.get('p')
    if isinstance(prezzo, (int, float)) and not isinstance(prezzo, bool) and 0 < prezzo < 1000:
        x['p'] = round(prezzo, 2)
    return x


def main():
    if len(sys.argv) not in (3, 4):
        errore('servono il file e la cartella')
    documento, cartella = leggi(sys.argv[1]), sys.argv[2]
    d, k, agg = documento.get('dati') or {}, str(documento.get('k', '')), str(documento.get('agg', ''))
    chieste = {str(p.get('f')) for p in d.get('prodotti') or [] if isinstance(p, dict)}
    nuove = foto_sue(sys.argv[3], cartella, chieste) if len(sys.argv) == 4 else False
    try:
        datetime.fromisoformat(agg.replace('Z', '+00:00'))
    except ValueError:
        errore('manca la data dell\'elenco')
    tel = re.sub(r'\D', '', str(d.get('tel', '')))
    if not 11 <= len(tel) <= 15:
        errore('manca il numero di WhatsApp')
    visti, prodotti = set(), []
    for p in d.get('prodotti') or []:
        x = prodotto(p, cartella) if isinstance(p, dict) else None
        if x and x['k'] not in visti:
            visti.add(x['k'])
            prodotti.append(x)
    if not prodotti:
        errore('l\'elenco dei prodotti è vuoto')
    giorni = sorted({g for g in d.get('giorni') or [] if isinstance(g, int) and 0 <= g <= 6})
    nuovo = {'v': 1, 'agg': agg, 'aperto': d.get('aperto') is not False, 'nome': testo(d.get('nome'), 80), 'ditta': testo(d.get('ditta'), 240), 'tel': tel,
             'giorni': giorni or [2, 3, 4, 5, 6], 'dalle': d.get('dalle') if ORA.fullmatch(str(d.get('dalle'))) else '08:00', 'alle': d.get('alle') if ORA.fullmatch(str(d.get('alle'))) else '12:00',
             'chiusi': [g for g in d.get('chiusi') or [] if GIORNO.fullmatch(str(g))][:60], 'aperti': [g for g in d.get('aperti') or [] if GIORNO.fullmatch(str(g))][:60],
             'avviso': testo(d.get('avviso'), 200), **dove(d), 'prodotti': prodotti}
    percorso = os.path.join(cartella, 'shop', 'prodotti.json')
    try:
        prima = json.load(open(percorso, encoding='utf-8'))
    except (OSError, ValueError):
        prima = None
    # un elenco più vecchio di quello online non lo sostituisce mai
    if prima and prima.get('agg', '') > agg:
        errore('sul sito c\'è già un elenco più nuovo')
    # le foto sue che nessun prodotto usa più
    usate = {p['f'] for p in prodotti}
    for f in glob.glob(os.path.join(cartella, 'shop', 'foto', 'mia-*.webp')):
        if 'foto/' + os.path.basename(f) not in usate:
            os.remove(f)
    if prima == nuovo and not nuove:
        print('UGUALE')
        return
    with open(percorso, 'w', encoding='utf-8') as f:
        json.dump(nuovo, f, ensure_ascii=False, separators=(',', ':'))
        f.write('\n')
    print('CAMBIATO', k, agg, 'prodotti:', len(prodotti), 'al banco:', sum(p['b'] for p in prodotti), 'con prezzo:', sum('p' in p for p in prodotti))


main()
