"""SYNTHETIC templated incident messages. Not real reports, not reviewed by a native Telugu speaker.

Every template is one group; splits hold out whole groups. A leading "!" marks a negation
case and "?" an uncertainty case. Labelling rules: a negated road claim is still a road claim;
a negated event (nobody stranded, not raining) is OTHER; "I don't know / not sure" is UNKNOWN.
{p} is a place name.
"""
from __future__ import annotations

import hashlib
import json
import random

LABELS = ["MEDICAL_ACCESS", "ROAD_ACCESS_CLAIM", "STRANDED", "RAIN_EVENT", "RISING_WATER_REPORT",
          "SHELTER_REQUEST", "OTHER", "UNKNOWN"]
LANGUAGES = ["en", "te", "te_latn", "mixed"]

T = {
    "MEDICAL_ACCESS": {
        "en": ["need an ambulance at {p}", "pregnant woman in {p} must reach hospital",
               "old man having chest pain near {p}", "we cannot get to the clinic from {p}",
               "medicines finished for a diabetic patient in {p}", "child has high fever, no way to doctor",
               "dialysis patient at {p} needs to travel today", "!ambulance has not reached {p} yet, patient is serious"],
        "te": ["{p} లో అంబులెన్స్ కావాలి", "గర్భిణీ స్త్రీని ఆసుపత్రికి తీసుకెళ్ళాలి",
               "{p} దగ్గర ఒక వృద్ధుడికి ఛాతీ నొప్పి", "ఆసుపత్రికి వెళ్ళడానికి దారి లేదు",
               "షుగర్ రోగికి మందులు అయిపోయాయి", "పిల్లాడికి తీవ్రమైన జ్వరం, డాక్టర్ కావాలి",
               "{p} లో రోగి పరిస్థితి విషమంగా ఉంది", "!{p} కి ఇంకా అంబులెన్స్ రాలేదు, రోగి సీరియస్"],
        "te_latn": ["{p} lo ambulance kavali", "garbhini ni hospital ki teesukellali",
                    "{p} daggara thatha ki chathi noppi", "hospital ki velladaniki daari ledu",
                    "sugar patient ki mandulu aipoyayi", "pillodiki ekkuva jwaram, doctor kavali",
                    "{p} lo patient condition serious ga undi", "!{p} ki inka ambulance raledu, rogi paristhiti bagoledu"],
        "mixed": ["{p} లో urgent ambulance kavali", "pregnant lady ని hospital కి తీసుకెళ్ళాలి",
                  "doctor కావాలి, patient is serious at {p}", "మా nanna ki chest pain, please help",
                  "insulin అయిపోయింది, need medicine in {p}", "child ki fever ఎక్కువగా ఉంది, clinic ki vellali",
                  "emergency medical help కావాలి {p}", "!108 ambulance ఇంకా raledu, bleeding is not stopping"],
    },
    "ROAD_ACCESS_CLAIM": {
        "en": ["the road to {p} is blocked", "bridge near {p} is closed to vehicles",
               "causeway at {p} is open now", "tree fallen across the {p} road",
               "buses cannot cross the culvert at {p}", "only tractors can pass the {p} route",
               "!the road to {p} is not blocked, vehicles are moving", "!{p} bridge is not safe to cross"],
        "te": ["{p} వెళ్ళే రోడ్డు మూసుకుపోయింది", "{p} దగ్గర వంతెన మూసివేశారు",
               "{p} కాజ్‌వే ఇప్పుడు తెరిచి ఉంది", "{p} రోడ్డు మీద చెట్టు పడిపోయింది",
               "కల్వర్టు మీద బస్సులు వెళ్ళలేవు", "{p} దారిలో ట్రాక్టర్లు మాత్రమే వెళ్తున్నాయి",
               "!{p} రోడ్డు మూసుకుపోలేదు, వాహనాలు వెళ్తున్నాయి", "!{p} వంతెన మీద రాకపోకలు లేవు"],
        "te_latn": ["{p} velle road band ayindi", "{p} daggara vantena moosesaru",
                    "{p} causeway ippudu open ga undi", "{p} road meeda chettu padipoyindi",
                    "culvert meeda bassulu vellalevu", "{p} daarilo tractor lu matrame veltunnayi",
                    "!{p} road band kaledu, bandlu veltunnayi", "!{p} bridge meeda rakapokalu levu"],
        "mixed": ["{p} road బంద్ అయింది", "bridge మూసేశారు near {p}",
                  "{p} వంతెన open ga undi now", "చెట్టు పడింది, road block at {p}",
                  "bus లు cross cheyalevu {p} culvert", "{p} route లో only bikes veltunnayi",
                  "!road block కాలేదు, traffic is moving at {p}", "!{p} bridge మీద vehicles allow cheyatledu"],
    },
    "STRANDED": {
        "en": ["we are stuck on a rooftop in {p}", "ten people stranded near {p}",
               "family trapped inside house at {p}", "our vehicle is stuck and we cannot get out",
               "farmers marooned in the fields beyond {p}", "school children waiting, unable to return home from {p}",
               "please rescue us, surrounded on all sides", "!we cannot leave {p}, nobody has come to rescue us"],
        "te": ["{p} లో మేము డాబా మీద చిక్కుకున్నాం", "{p} దగ్గర పది మంది చిక్కుకుపోయారు",
               "ఒక కుటుంబం ఇంట్లో ఇరుక్కుపోయింది", "మా బండి ఇరుక్కుంది, బయటకు రాలేకపోతున్నాం",
               "రైతులు పొలాల్లో చిక్కుకున్నారు", "బడి పిల్లలు ఇంటికి రాలేక ఉండిపోయారు",
               "మమ్మల్ని కాపాడండి, చుట్టూ నీళ్ళే", "!{p} నుంచి బయటపడలేకపోతున్నాం, ఎవరూ రాలేదు"],
        "te_latn": ["{p} lo memu daaba meeda chikkukunnam", "{p} daggara padi mandi chikkukupoyaru",
                    "oka kutumbam intlo irukkupoyindi", "maa bandi irukkundi, bayataki ralekapotunnam",
                    "raitulu polallo chikkukunnaru", "badi pillalu intiki raleka undipoyaru",
                    "mammalni kapadandi, chuttu neelle", "!{p} nunchi bayatapadalekapotunnam, evaru raledu"],
        "mixed": ["{p} లో we are stuck", "పది మంది stranded near {p}",
                  "family ఇంట్లో trapped ayindi", "మా car stuck, please rescue",
                  "farmers పొలాల్లో chikkukunnaru", "children stuck at school, ఇంటికి ralekapotunnaru",
                  "rescue team పంపండి, memu chikkukunnam", "!బయటకు రాలేము, no one came to {p}"],
    },
    "RAIN_EVENT": {
        "en": ["heavy rain in {p} since morning", "it is pouring continuously here",
               "cloudburst near {p}", "light showers started at {p}",
               "rain has not stopped for two days", "thunderstorm and downpour over {p}",
               "very intense rainfall right now", "!the rain is not stopping in {p}"],
        "te": ["{p} లో పొద్దున్నుంచి భారీ వర్షం", "ఇక్కడ ఎడతెరిపి లేకుండా వాన పడుతోంది",
               "{p} దగ్గర కుండపోత వర్షం", "{p} లో చిరుజల్లులు మొదలయ్యాయి",
               "రెండు రోజులుగా వాన కురుస్తూనే ఉంది", "ఉరుములు మెరుపులతో వర్షం",
               "ఇప్పుడు చాలా జోరుగా వాన", "!{p} లో వర్షం ఆగడం లేదు"],
        "te_latn": ["{p} lo poddunnunchi bhari varsham", "ikkada edateripi lekunda vaana padutondi",
                    "{p} daggara kundapotha varsham", "{p} lo chirujallulu modalayyayi",
                    "rendu rojuluga vaana kurustune undi", "urumulu merupulatho varsham",
                    "ippudu chala joruga vaana", "!{p} lo varsham aagadam ledu"],
        "mixed": ["{p} లో heavy rain", "continuous గా వాన padutondi",
                  "భారీ వర్షం since morning at {p}", "rain మొదలైంది in {p}",
                  "two days నుంచి rain aagaledu", "thunder తో జోరు వాన",
                  "ఇక్కడ full varsham, very heavy", "!వాన ఆగట్లేదు, still raining at {p}"],
    },
    "RISING_WATER_REPORT": {
        "en": ["water level is rising fast at {p}", "stream near {p} is overflowing",
               "flood water entering houses in {p}", "tank bund at {p} is about to overtop",
               "river has swollen and water is coming up", "water is knee deep and increasing",
               "lake overflow reaching the lanes of {p}", "!the water at {p} is not going down, it keeps rising"],
        "te": ["{p} లో నీటి మట్టం వేగంగా పెరుగుతోంది", "{p} దగ్గర వాగు పొంగుతోంది",
               "వరద నీరు ఇళ్ళలోకి వస్తోంది", "{p} చెరువు కట్ట పైనుంచి నీళ్ళు పారేలా ఉన్నాయి",
               "నది ఉప్పొంగి నీరు పైకి వస్తోంది", "నీళ్ళు మోకాళ్ళ లోతు ఉన్నాయి, ఇంకా పెరుగుతున్నాయి",
               "చెరువు అలుగు పోసి వీధుల్లోకి నీరు", "!{p} లో నీళ్ళు తగ్గడం లేదు, పెరుగుతూనే ఉన్నాయి"],
        "te_latn": ["{p} lo neeti mattam vegamga perugutondi", "{p} daggara vaagu pongutondi",
                    "varada neeru illaloki vastondi", "{p} cheruvu katta painunchi neellu paarela unnayi",
                    "nadi upponginchi neeru paiki vastondi", "neellu mokalla lothu unnayi, inka perugutunnayi",
                    "cheruvu alugu posi veedhulloki neeru", "!{p} lo neellu taggadam ledu, perugutune unnayi"],
        "mixed": ["{p} లో water level perugutondi", "వాగు overflow అవుతోంది near {p}",
                  "flood water ఇళ్ళలోకి vastondi", "చెరువు full ayindi, overflowing at {p}",
                  "river పొంగింది, water coming up", "నీళ్ళు knee level, still increasing",
                  "lake నీరు streets loki vachindi", "!water తగ్గట్లేదు, rising continuously in {p}"],
    },
    "SHELTER_REQUEST": {
        "en": ["we need a safe place to stay in {p}", "where is the relief camp near {p}",
               "our house collapsed, need shelter tonight", "thirty families require temporary accommodation",
               "please open the school building for people to sleep", "need blankets and a roof for the night",
               "can we move to a shelter from {p}", "!we have no place to stay tonight in {p}"],
        "te": ["{p} లో మాకు ఉండటానికి సురక్షిత స్థలం కావాలి", "{p} దగ్గర పునరావాస కేంద్రం ఎక్కడ ఉంది",
               "మా ఇల్లు కూలిపోయింది, ఆశ్రయం కావాలి", "ముప్పై కుటుంబాలకు తాత్కాలిక వసతి కావాలి",
               "జనం పడుకోవడానికి బడి భవనం తెరవండి", "రాత్రికి దుప్పట్లు, నీడ కావాలి",
               "{p} నుంచి శిబిరానికి వెళ్ళవచ్చా", "!ఈ రాత్రి ఉండటానికి మాకు చోటు లేదు"],
        "te_latn": ["{p} lo maku undataniki surakshita sthalam kavali", "{p} daggara punaravasa kendram ekkada undi",
                    "maa illu koolipoyindi, aashrayam kavali", "muppai kutumbalaku tatkalika vasathi kavali",
                    "janam padukovadaniki badi bhavanam teravandi", "ratriki duppatlu, needa kavali",
                    "{p} nunchi shibiraniki vellavacha", "!ee ratri undataniki maku chotu ledu"],
        "mixed": ["మాకు shelter కావాలి in {p}", "relief camp ఎక్కడ undi",
                  "ఇల్లు కూలింది, need a place to stay", "families కి temporary వసతి kavali",
                  "school building open చేయండి for shelter", "రాత్రికి blankets kavali",
                  "{p} నుంచి camp ki shift avvacha", "!stay cheyadaniki చోటు లేదు tonight"],
    },
    "OTHER": {
        "en": ["when will the electricity bill be collected", "good morning everyone",
               "mobile network is slow in {p}", "the market in {p} is open on sunday",
               "!nobody is stranded in {p}, all are fine", "!no ambulance is needed any more",
               "!it is not raining in {p} today", "!water level is not rising, no need for shelter"],
        "te": ["కరెంటు బిల్లు ఎప్పుడు కట్టాలి", "అందరికీ శుభోదయం",
               "{p} లో ఫోన్ సిగ్నల్ సరిగా లేదు", "{p} సంత ఆదివారం ఉంటుంది",
               "!{p} లో ఎవరూ చిక్కుకోలేదు, అందరూ క్షేమం", "!ఇప్పుడు అంబులెన్స్ అవసరం లేదు",
               "!{p} లో ఈ రోజు వర్షం పడటం లేదు", "!నీటి మట్టం పెరగడం లేదు, ఆశ్రయం అక్కర్లేదు"],
        "te_latn": ["current bill eppudu kattali", "andariki shubhodayam",
                    "{p} lo phone signal sariga ledu", "{p} santha aadivaram untundi",
                    "!{p} lo evaru chikkukoledu, andaru kshemam", "!ippudu ambulance avasaram ledu",
                    "!{p} lo ee roju varsham padatam ledu", "!neeti mattam peragadam ledu, aashrayam akkarledu"],
        "mixed": ["current bill ఎప్పుడు pay cheyali", "అందరికీ good morning",
                  "{p} లో network slow గా undi", "ration shop timings చెప్పండి please",
                  "!evaru stuck కాలేదు, all safe in {p}", "!ambulance అవసరం లేదు now",
                  "!ఈ రోజు no rain at {p}", "!water పెరగట్లేదు, shelter not needed"],
    },
    "UNKNOWN": {
        "en": ["something happened near {p}", "?not sure whether the road is open or closed",
               "?i don't know if anyone is stuck there", "?heard some rumour about {p}, cannot confirm",
               "please check", "?maybe there is water, maybe not", "hello are you there", "?no idea what the situation is"],
        "te": ["{p} దగ్గర ఏదో జరిగింది", "?రోడ్డు తెరిచి ఉందో లేదో తెలియదు",
               "?అక్కడ ఎవరైనా ఉన్నారో లేదో తెలియదు", "?{p} గురించి ఏదో పుకారు విన్నాను",
               "ఒకసారి చూడండి", "?నీళ్ళు ఉన్నాయేమో, లేవేమో", "హలో వినిపిస్తోందా", "?పరిస్థితి ఏంటో అర్థం కావట్లేదు"],
        "te_latn": ["{p} daggara edo jarigindi", "?road open undo ledo teliyadu",
                    "?akkada evaraina unnaro ledo teliyadu", "?{p} gurinchi edo pukaru vinnanu",
                    "okasari chudandi", "?neellu unnayemo, levemo", "hello vinipistonda", "?paristhiti ento ardham kavatledu"],
        "mixed": ["{p} లో something jarigindi", "?road open ఆ closed ఆ not sure",
                  "?ఎవరైనా stuck ఆ, i don't know", "?{p} గురించి rumour విన్నాను",
                  "please ఒకసారి check cheyandi", "?may be నీళ్ళు ఉన్నాయి, not confirmed",
                  "hello ఎవరైనా unnara", "?situation ఏంటో teliyadu"],
    },
}

PLACES_LATN = ["Medak", "Kamareddy", "Yellareddy", "Banswada", "Toopran", "Ramayampet", "Papannapet", "Nagireddypet"]
PLACES_TE = ["మెదక్", "కామారెడ్డి", "ఎల్లారెడ్డి", "బాన్సువాడ", "తూప్రాన్", "రామాయంపేట", "పాపన్నపేట", "నాగిరెడ్డిపేట"]
PREFIX = {"en": ["", "", "sir ", "urgent: ", "update - "], "te": ["", "", "సార్ ", "అండి ", "గమనిక: "],
          "te_latn": ["", "", "sir ", "andi ", "anna "], "mixed": ["", "", "sir ", "సార్ ", "urgent: "]}
SUFFIX = {"en": ["", "", " please", " now", "!!"], "te": ["", "", " దయచేసి", " ఇప్పుడే", "!!"],
          "te_latn": ["", "", " dayachesi", " please", "!!"], "mixed": ["", "", " please", " అండి", "!!"]}


def build(variants: int = 10, seed: int = 7) -> list[dict]:
    rng = random.Random(seed)
    rows = []
    for label in LABELS:
        for lang in LANGUAGES:
            for index, template in enumerate(T[label][lang]):
                negation, uncertain = template.startswith("!"), template.startswith("?")
                body = template.lstrip("!?")
                seen: set[str] = set()
                for _ in range(variants):
                    places = PLACES_TE if lang == "te" else PLACES_LATN
                    text = rng.choice(PREFIX[lang]) + body.replace("{p}", rng.choice(places)) + rng.choice(SUFFIX[lang])
                    if text not in seen:
                        seen.add(text)
                        rows.append({"text": text, "label": label, "language": lang, "group": f"{label}/{lang}/{index}",
                                     "negation": negation, "uncertain": uncertain, "source_class": "SYNTHETIC"})
    return rows


def split(rows: list[dict], seed: int) -> dict[str, list[dict]]:
    """Per (label, language): 2 template groups to test, 1 to validation, the other 5 to train."""
    rng = random.Random(seed)
    assignment = {}
    for label in LABELS:
        for lang in LANGUAGES:
            order = list(range(len(T[label][lang])))
            rng.shuffle(order)
            for position, index in enumerate(order):
                assignment[f"{label}/{lang}/{index}"] = "test" if position < 2 else "val" if position < 3 else "train"
    out: dict[str, list[dict]] = {"train": [], "val": [], "test": []}
    for row in rows:
        out[assignment[row["group"]]].append(row)
    return out


def jsonl(rows: list[dict]) -> bytes:
    return "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows).encode("utf-8")


def fingerprint(rows: list[dict]) -> str:
    return "sha256:" + hashlib.sha256(jsonl(rows)).hexdigest()
