"""Detección de datos personales en informes sociales (español de España).

Capas, de más fiable a menos (cuando dos hallazgos se solapan gana la primera):

0. Formato fijo con validación: IBAN (mod 97), NSS (control mod 97), DNI/NIE (letra de
   control), correo, teléfono, fecha de nacimiento (solo con contexto «nacida el», «F. nac.»…)
   y número de expediente (solo con contexto «Exp.», «expediente»…).
1. Direcciones: tipo de vía + nombre + número + piso/puerta + código postal.
2. Centros con nombre propio: «CEIP San Isidro», «Centro de Salud Las Margaritas», «… S.L.».
3. Personas por reglas: nombre de pila conocido + apellidos, o tratamiento («Sra. Pérez»).
4. Localidades por contexto: tras una dirección o un código postal, «reside en X», «vive en X».
5-7. NER de spaCy (es_core_news_md, cargado en local a través de Presidio): PER, LOC, ORG,
   filtrados (inicio de frase, meses, días, «Unidad familiar», «Servicios Sociales»…). A
   principio de frase se quitan los adverbios y verbos que el NER pega al nombre («Después
   López Ruiz», «Acude Carmen Ortega»).
8. Propagación: cada nombre, apellido o localidad ya detectado se tapa en el resto del texto
   (también en MAYÚSCULAS, y en minúscula si no es palabra corriente o lleva iniciales delante).
   Y cada valor ya detectado, de cualquier tipo, en todas sus demás apariciones (un expediente
   suelto en una celda; los formatos fijos, también con otros separadores), como el mismo dato y
   sin tocar lo que ya tapa un hallazgo más largo.
9. Lista «siempre tapar» (tipo OTRO): gana a todo salvo que ya quede dentro de otro hallazgo.

Además: tablas («Nombre | Parentesco | F. nac.», tabuladores, «Localidad: X»), el orden
«APELLIDO APELLIDO, Nombre», un municipio conocido de la lista de ``nombres.py`` y, si el texto
está escrito casi todo en minúscula (notas rápidas), reglas propias para ese caso.

Después, las apariciones se agrupan en Datos (ver ``_agrupar_personas`` para la regla de
personas con variantes).
"""

from __future__ import annotations

import os
import re
import threading
from dataclasses import dataclass, field

from .nombres import (
    APELLIDOS_SET,
    MUNICIPIOS,
    MUNICIPIOS_RIESGO_MINUS,
    NOMBRES_AMBIGUOS,
    NOMBRES_SET,
    mismo_nombre_de_pila,
    plegar,
    sexo_de,
)

TIPOS = [
    "PERSONA", "DIRECCION", "LOCALIDAD", "DNI", "TELEFONO", "CORREO",
    "FECHA_NAC", "EXPEDIENTE", "CENTRO", "IBAN", "NSS", "OTRO",
]


@dataclass
class Hallazgo:  # una aparición en el texto
    inicio: int
    fin: int
    texto: str
    tipo: str
    dato_id: str


@dataclass
class Dato:  # una entidad (agrupa variantes: «Laura Pérez Gómez», «Laura»)
    id: str
    tipo: str
    valor: str
    variantes: list[str]
    apariciones: int


# --------------------------------------------------------------------------------------
# Motor NLP (Presidio + spaCy local, sin red)

_MODELO = "es_core_news_md"
_motor_lock = threading.Lock()
_motor: tuple | None = None


def cargar_motor():
    """Carga (una vez) Presidio con spaCy es_core_news_md desde el disco.

    No se usa ``NlpEngineProvider.create_engine()`` tal cual porque su ``load()`` llama a
    ``spacy.cli.download`` si cree que el modelo no está instalado (en un ejecutable
    empaquetado los metadatos pueden faltar). Aquí se construye el motor con la
    configuración del proveedor y se le inyecta el modelo cargado con ``spacy.load``:
    si el modelo no está, falla en local, nunca descarga nada.
    """
    global _motor
    if _motor is not None:
        return _motor
    with _motor_lock:
        if _motor is not None:
            return _motor
        import spacy
        from presidio_analyzer import AnalyzerEngine, RecognizerRegistry
        from presidio_analyzer.nlp_engine import NerModelConfiguration, NlpEngineProvider, SpacyNlpEngine
        from presidio_analyzer.predefined_recognizers import SpacyRecognizer

        ruta = os.environ.get("ANONIMIZADOR_MODELO_SPACY", _MODELO)
        nlp = spacy.load(ruta)
        proveedor = NlpEngineProvider(
            nlp_configuration={
                "nlp_engine_name": "spacy",
                "models": [{"lang_code": "es", "model_name": _MODELO}],
            }
        )
        conf = proveedor.nlp_configuration
        motor = SpacyNlpEngine(
            models=conf["models"],
            ner_model_configuration=NerModelConfiguration(labels_to_ignore=["MISC"]),
        )
        motor.nlp = {"es": nlp}  # inyectado: no se llama a load() → no hay descarga posible
        registro = RecognizerRegistry(supported_languages=["es"])
        registro.add_recognizer(
            SpacyRecognizer(
                supported_language="es",
                supported_entities=["PERSON", "LOCATION", "ORGANIZATION"],
            )
        )
        analizador = AnalyzerEngine(
            registry=registro, nlp_engine=motor, supported_languages=["es"]
        )
        _motor = (analizador, motor)
        return _motor


# --------------------------------------------------------------------------------------
# Utilidades

MAY = "A-ZÁÉÍÓÚÑÜÀÈÌÒÙÇÂÊÎÔÛÄËÏÖĂȘȚŞŢŁŻŹĆŃŚĘĄČŠŽ"
MIN = "a-záéíóúñüçàèìòùâêîôûäëïöășțşţłżźćńśęąčšžœæı"
LET = MAY + MIN
PALABRA_MAY = rf"(?:[LD]['’])?[{MAY}][{MIN}·]+(?:-[{MAY}][{MIN}]+)?"
PALABRA_MIN = rf"[{MIN}][{MIN}·]+"

MESES = "enero febrero marzo abril mayo junio julio agosto septiembre setiembre octubre noviembre diciembre".split()
DIAS = "lunes martes miércoles miercoles jueves viernes sábado sabado domingo".split()
MES_RE = "(?:" + "|".join(MESES) + ")"

# Palabras que aparecen con mayúscula en informes y no son datos personales.
GENERICAS = {
    plegar(p)
    for p in """
    unidad familiar familia titular usuario usuaria solicitante cónyuge conyuge menor menores madre padre hijo hija
    hijos hijas abuela abuelo nieto nieta hermano hermana pareja tutor tutora informe informes social sociales servicio
    servicios municipal municipales seguridad visita visitas domicilio domiciliaria valoración valoracion diagnóstico
    diagnostico situación situacion intervención intervencion plan observaciones antecedentes composición composicion
    datos dato motivo propuesta propuestas seguimiento trabajadora trabajador educadora educador psicóloga psicologa
    profesional ayuntamiento comunidad ley renta mínima minima ingreso vital inserción insercion dependencia grado
    discapacidad salud mental atención atencion primaria policía policia guardia civil juzgado fiscalía fiscalia orden
    protección proteccion víctima victima violencia género genero mujer mujeres sr sra srta don doña dña dr dra
    tel telf tlf tfno móvil movil fijo teléfono telefono teléfonos telefonos correo email dirección direccion fecha nacimiento nombre apellidos dni nie nss
    expediente referencia contacto desarrollo vivienda pendiente nota confidencial protocolo absentismo escolar
    guardadora persona atendida cuenta bancaria punto observatorio regional equipo infancia adolescencia banco
    alimentos oficina mediadora sepe emvs sad uts csm imv rmi eso pnc ibi irpf sms whatsapp total ninguno ninguna
    estado civil estudios nacionalidad local centro colegio hospital residencia asociación
    asociacion fundación fundacion escuela consultorio instituto prestación prestacion económica economica
    pensión pension contributiva subsidio empleo desempleo ayuda emergencia teleasistencia caritas cáritas cruz roja
    agente juez jueza magistrado abogado abogada procurador médico medico médica medica enfermera enfermero
    psiquiatra pediatra orientadora orientador profesora profesor maestro maestra directora director
    mes año semana día dia hoy ayer mañana tarde noche se la el los las en de del y que no si su sus un una con por
    para al lo le les ha han es son fue era está esta este esto ese esa ambos ambas tiene tienen refiere presenta
    durante desde hasta tras según segun sin sobre entre actualmente existe se tres dos uno
    parentesco localidad municipio población poblacion programa contacto zona norte sur este oeste régimen regimen
    acuerdos acuerdo plazo próxima proxima revisión revision sanitaria familiares conviven convive cabecera hora
    alzheimer parkinson ictus epoc diabetes neurología neurologia cardiología cardiologia psiquiatría psiquiatria
    pediatría pediatria traumatología traumatologia oncología oncologia geriatría geriatria urgencias deterioro
    cognitivo hipertensión hipertension depresión depresion ansiedad esquizofrenia demencia autismo tdah
    vd tfno mail dom pend usuario usuaria obs dpto agencia reforma reeducación reeducacion reinserción reinsercion
    infractor medio abierto grado medio superior bachillerato primaria secundaria infantil
    departamento orientación orientacion número numero garantizada ciudadanía ciudadania comunitarios comunitaria
    concello ajuntament fdo firmado alumno alumna lugar asistentes asistente orden acta reunión reunion asunto
    hermano hermana educador educadora logopeda tutora tutor psicólogo psicologo
    """.split()
} | {plegar(m) for m in MESES} | {plegar(d) for d in DIAS}

# Palabras corrientes que abren frase con mayúscula y el NER pega al nombre que sigue
# («Después López Ruiz volvió»). Nunca son nombre ni apellido (sin «Mas», «Peró»: sí lo son).
INICIO_FRASE = {
    plegar(p)
    for p in """
    después despues luego entonces además ademas también tambien tampoco ahora antes ya aún aun todavía todavia
    finalmente posteriormente anteriormente previamente seguidamente inicialmente recientemente nuevamente asimismo
    igualmente así asi allí alli aquí aqui allá alla siempre nunca jamás jamas quizá quiza quizás quizas
    anoche anteayer cuando aunque mientras porque pues primero primeramente igual incluso solo sólo
    efectivamente claramente sinceramente ojalá ojala
    """.split()
}
GENERICAS |= INICIO_FRASE

PAISES = {
    plegar(p)
    for p in """España Marruecos Rumanía Rumania Argelia Senegal Nigeria Colombia Ecuador Perú Peru Venezuela Bolivia
    Paraguay Argentina Honduras Nicaragua México Mexico Cuba China Ucrania Rusia Bulgaria Polonia Portugal Francia
    Italia Alemania Reino Unido Brasil Pakistán Pakistan India Mali Malí Gambia Guinea Mauritania Siria Georgia
    Europa África Africa América Latinoamérica Magreb""".split()
}

# plegados, como se comparan («Dña» → «dna»)
TITULOS_F = {plegar(t) for t in ("sra", "srta", "srª", "dña", "dª", "doña", "dra", "doctora", "sor")}
TITULOS_M = {plegar(t) for t in ("sr", "d", "don", "dr", "doctor")}
TITULO_RE = re.compile(
    r"\b(Sra|Srta|Sr\.?ª|Sr|Dña|D\.?ª|D|Don|Doña|Dra|Dr|Doctora|Doctor|Sor)(?:\.|\b)\s*$"
)


def _sexo_titulo(t: str) -> str | None:
    """«Sr.» → 'M', «Sra.», «Sr.ª», «D.ª» → 'F'; None si no es tratamiento."""
    p = plegar(t).replace(".", "")
    return "F" if p in TITULOS_F else "M" if p in TITULOS_M else None

CONECTORES_PERSONA = {
    "de", "del", "la", "las", "los", "y", "i", "el", "al", "ben", "abu", "da", "do", "das", "dos", "van", "von",
}
PREFIJOS_NO_PERSONA = re.compile(
    r"(?:\b(?:San|Santa|Santo|Virgen|Nuestra Señora de|Infanta|Infante|Beato|Beata|Reina|Rey|Príncipe|Princesa|"
    r"Hospital|Colegio|Instituto|Calle|Avenida|Plaza|Paseo|Barrio)\s+(?:de\s+(?:la\s+|los\s+)?)?)$"
)

PALABRA_RE = re.compile(rf"[{LET}]+(?:[-'’·][{LET}]+)*")


def _es_mayus(p: str) -> bool:
    return p[:1].isupper()


def _fin_frase_antes(texto: str, i: int) -> bool:
    """¿Empieza frase (o línea) en la posición i?"""
    j = i - 1
    while j >= 0 and texto[j] in " \t\u00a0":
        j -= 1
    if j < 0:
        return True
    return texto[j] in ".!?:\n;—–-(\"«" or texto[j:j + 1] == "\r"


@dataclass
class _Cand:
    inicio: int
    fin: int
    tipo: str
    prio: int
    recortable: bool = False
    info: dict = field(default_factory=dict)


# --------------------------------------------------------------------------------------
# 0. Formato fijo

LETRAS_DNI = "TRWAGMYFPDXBNJZSQVHLCKE"


def letra_dni(numero: int) -> str:
    return LETRAS_DNI[numero % 23]


def dni_valido(s: str) -> bool:
    t = re.sub(r"[\s.\-]", "", s).upper()
    m = re.fullmatch(r"(\d{8})([A-Z])", t)
    if m:
        return letra_dni(int(m.group(1))) == m.group(2)
    m = re.fullmatch(r"([XYZ])(\d{7})([A-Z])", t)
    if m:
        return letra_dni(int(str("XYZ".index(m.group(1))) + m.group(2))) == m.group(3)
    return False


def iban_valido(s: str) -> bool:
    t = re.sub(r"[\s\-]", "", s).upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", t):
        return False
    r = t[4:] + t[:4]
    num = "".join(str(int(c, 36)) for c in r)
    return int(num) % 97 == 1


def nss_control(provincia: int, numero: int) -> int:
    d = provincia * 10**7 + numero if numero < 10**7 else int(f"{provincia:02d}{numero:08d}")
    return d % 97


def nss_valido(s: str) -> bool:
    t = re.sub(r"[\s./\-]", "", s)
    if not re.fullmatch(r"\d{12}", t):
        return False
    return nss_control(int(t[:2]), int(t[2:10])) == int(t[10:])


LONG_IBAN = {"ES": 24, "PT": 25, "FR": 27, "DE": 22, "IT": 27, "GB": 22, "BE": 16, "NL": 18, "RO": 24, "AD": 24}

RE_CORREO = re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}")
RE_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[ \-]?[A-Z0-9]){11,30}")
RE_NSS = re.compile(r"(?<![\d])(\d{2})[ ./\-]?(\d{8})[ ./\-]?(\d{2})(?![\d])")
RE_DNI = re.compile(r"(?<![\w.])(\d{1,2}\.?\d{3}\.?\d{3})[ .\-]?([A-Za-z])(?![\w])")
RE_NIE = re.compile(r"(?<![\w])([XYZxyz])[ .\-]?(\d{7})[ .\-]?([A-Za-z])(?![\w])")
RE_TEL = re.compile(
    r"(?<![\w+])(?:(?:\+|00)34[ \u00a0.\-]?|\(\+?34\)[ \u00a0]?)?[6789](?:[ \u00a0.\-]?\d){8}(?![\d])(?![ .\-]\d)"
)
_FECHA = (
    rf"(?:\d{{1,2}}[/.\-]\d{{1,2}}[/.\-](?:\d{{4}}|\d{{2}})(?!\d)"
    rf"|\d{{1,2}}\s+de\s+{MES_RE}\s+(?:de\s+|del\s+)?\d{{4}}"
    rf"|{MES_RE}\s+de\s+\d{{4}}"
    rf"|(?:19|20)\d{{2}}(?!\d))"
)
RE_FECHA_NAC = re.compile(
    r"(?i:\b(?:nacid[oa]s?|naci[óo]|fecha\s+de\s+nacimiento|f(?:echa)?\.?\s*(?:de\s+)?nac(?:imiento|\.)?|"
    r"f\.\s*n\.|fec\.\s*nac\.?|n\.\s*nac\.?|nac\b\.?|año\s+de\s+nacimiento))"
    r"(?:[ \t]*[:,.|\-]?[ \t]*)"
    rf"(?:en[ \t]+(?P<lugar>{PALABRA_MAY}(?:[ \t]+(?:de[ \t]+)?{PALABRA_MAY}){{0,2}})[ \t]+)?"
    r"(?i:(?:el\s+(?:día\s+)?|en\s+(?:el\s+año\s+)?|en\s+)?)"
    rf"(?P<f>(?i:{_FECHA}))"
)
RE_EXPEDIENTE = re.compile(
    r"(?i:\b(?:n\.?\s?[º°o]\.?\s*(?:de\s+)?)?(?:expediente|expte\.?|exp\.|historia\s+cl[íi]nica|"
    r"h\.\s?c\.|n[º°]\s*de\s+historia)(?:\s+(?:de|del)\s+[a-záéíóú]+){0,2})"
    r"(?i:\s*(?:n\.?\s?[º°]\.?|núm\.?|número))?[ \t]*[:.|]?[ \t]*"
    r"(?P<e>(?=[A-Za-z0-9/.\-]*\d)[A-Za-z0-9][A-Za-z0-9/.\-]*[A-Za-z0-9])"
)


def _formato_fijo(texto: str) -> list[_Cand]:
    out: list[_Cand] = []
    for m in RE_CORREO.finditer(texto):
        out.append(_Cand(m.start(), m.end(), "CORREO", 0))
    for m in RE_IBAN.finditer(texto):
        bruto = m.group(0)
        pais = bruto[:2]
        # recortar a la longitud del país (o la más larga válida)
        alnum_pos = [i for i, c in enumerate(bruto) if c.isalnum()]
        largos = [LONG_IBAN[pais]] if pais in LONG_IBAN else range(len(alnum_pos), 14, -1)
        for n in largos:
            if n > len(alnum_pos):
                continue
            fin = alnum_pos[n - 1] + 1
            if iban_valido(bruto[:fin]):
                out.append(_Cand(m.start(), m.start() + fin, "IBAN", 0))
                break
    for m in RE_NSS.finditer(texto):
        if nss_valido(m.group(0)):
            out.append(_Cand(m.start(), m.end(), "NSS", 0))
    for m in RE_DNI.finditer(texto):
        num = m.group(1).replace(".", "")
        if len(num) == 8 and dni_valido(num + m.group(2)):
            out.append(_Cand(m.start(), m.end(), "DNI", 0))
    for m in RE_NIE.finditer(texto):
        if dni_valido(m.group(1) + m.group(2) + m.group(3)):
            out.append(_Cand(m.start(), m.end(), "DNI", 0))
    for m in RE_TEL.finditer(texto):
        out.append(_Cand(m.start(), m.end(), "TELEFONO", 0))
    for m in RE_FECHA_NAC.finditer(texto):
        out.append(_Cand(m.start("f"), m.end("f"), "FECHA_NAC", 0))
        # lugar de nacimiento justo detrás: «… 14.05.1988 en Bacău», «09/04/2008 (Tánger)»
        if m.group("lugar") and plegar(m.group("lugar")) not in PAISES:
            out.append(_Cand(m.start("lugar"), m.end("lugar"), "LOCALIDAD", 4))
        ml = RE_LUGAR_TRAS_FECHA.match(texto, m.end("f"))
        if ml:
            for g in ("loc", "prov"):
                if not ml.group(g):
                    continue
                loc = _limpiar_lugar(ml.group(g))
                if plegar(loc) not in PAISES and plegar(loc.split()[0]) not in GENERICAS:
                    out.append(_Cand(ml.start(g), ml.start(g) + len(loc), "LOCALIDAD", 4))
    for m in RE_EXPEDIENTE.finditer(texto):
        e = m.group("e")
        if sum(c.isdigit() for c in e) >= 2:
            out.append(_Cand(m.start("e"), m.end("e"), "EXPEDIENTE", 0))
    return out


# --------------------------------------------------------------------------------------
# 1. Direcciones

VIA_ABREV = (
    r"(?:C\s?/|C\.(?=\s)|Cl\.|Avda\.?|Avd\.|Av\.|Pza\.|Pl\.|Pº|P\.º|Ctra\.|Cmno\.|Trav\.|Rda\.|Gta\.|Urb\.|Psje\.|"
    r"Pol\.|Pg\.|Pje\.|Bº|Avgda\.|Av\.|Pça\.|Ptge\.)"
)
VIA_PALABRA = (
    r"(?:calle|avenida|plaza|paseo|camino|carretera|travesía|travesia|ronda|glorieta|callejón|callejon|"
    r"urbanización|urbanizacion|pasaje|rúa|cuesta|alameda|bulevar|polígono|poligono|costanilla|senda|"
    r"carrera|vía|via|plazuela|calleja|avinguda|carrer|plaça|passeig|camí|rambla|travessera|kalea|etorbidea|"
    r"plaza|praza|avenida|estrada|camiño|gran\s+v[ií]a|baixada|pujada)"
)
VIA = rf"(?<![\w])(?:(?i:{VIA_ABREV})|(?i:{VIA_PALABRA})(?![\w]))"
VIA_MIN = rf"(?<![\w])(?:(?i:{VIA_ABREV})|(?i:{VIA_PALABRA})(?![\w]))"
_CONEC = r"(?:de\s+la|de\s+las|de\s+los|de\s+les|de\s+l['’]|de|del|la|las|los|el|y|i|al|els|les|dels|d['’]|l['’]|da|do|das|dos)"
NOMBRE_VIA = rf"(?:{_CONEC}\s+)?(?:{PALABRA_MAY}|\d{{1,2}}\s+de\s+{PALABRA_MAY})(?:\s+(?:{_CONEC}\s+)?{PALABRA_MAY}){{0,5}}"
_SEP = r"(?:\s*,\s*|\s+)"
NUMERO_VIA = (
    rf"(?:{_SEP}km\.?\s*\d{{1,3}}(?:[.,]\d{{1,3}})?)?"
    rf"(?:{_SEP}(?:(?:n\.?\s?[º°]\.?|núm\.?|número)\s*\d{{1,4}}(?:\s?[A-Za-z](?![\w]))?"
    rf"|\d{{1,4}}(?![\s.]*[º°ª])(?:\s?[A-Ha-h](?![\w]))?(?![\d.,]\d)|s/n))?"
)
PISO = (
    r"(?:\d{1,2}\s?\.?\s?[º°ª](?:\s?[A-Z](?![\w]))?(?:\s(?:izquierda|derecha|centro|int\.?|ext\.?)(?![\w])|\s?(?:izda|izq|dcha|der)\.?(?![\w]))?"
    r"|\d{1,2}[A-H](?![\w])"
    r"|\d{1,2}(?:r|n|t|è|er)\.?(?:\s?\d{1,2}(?:a|ª|º)?)?(?![\w])"
    r"|(?i:baixos|àtic|atic|entresòl|entresol|soterrani)(?![\w])"
    r"|(?i:bajo|bj\.|ático|atico|entresuelo|entlo\.|principal|pral\.|sótano|semisótano)(?:\s?[A-Z](?![\w]))?"
    r"|(?i:esc(?:alera)?\.?|portal|bloque|blq\.|puerta|pta\.|piso|planta|casa|nave|local)\s*\d{1,3}[A-Za-z]?"
    r"|(?i:izquierda|derecha)(?![\w])|(?i:izda|izq|dcha)\.?)"
)
CP = r"(?:0[1-9]|[1-4]\d|5[0-2])\d{3}"
RE_DIRECCION = re.compile(
    rf"(?P<via>{VIA})\s*(?P<nombre>{NOMBRE_VIA})(?P<num>{NUMERO_VIA})"
    rf"(?P<piso>(?:{_SEP}{PISO}){{0,4}})(?P<cp>{_SEP}(?:(?i:c\.?\s?p\.?)\s*)?{CP}(?![\d]))?"
)
# Variante para notas escritas en minúscula: «c/ esparraguera 9, 2º dcha». Exige número.
NOMBRE_VIA_MIN = rf"(?:{_CONEC}\s+)?{PALABRA_MIN}(?:\s+(?:{_CONEC}\s+)?{PALABRA_MIN}){{0,3}}"
NUMERO_VIA_OBLIG = (
    rf"(?:{_SEP}km\.?\s*\d{{1,3}}(?:[.,]\d{{1,3}})?)?"
    rf"{_SEP}(?:(?:n\.?\s?[º°]\.?|núm\.?|número)\s*\d{{1,4}}|\d{{1,4}}(?![\s.]*[º°ª])(?:\s?[a-h](?![\w]))?(?![\d.,]\d)|s/n)"
)
RE_DIRECCION_MIN = re.compile(
    rf"(?P<via>{VIA_MIN})\s*(?P<nombre>{NOMBRE_VIA_MIN})(?P<num>{NUMERO_VIA_OBLIG})"
    rf"(?P<piso>(?:{_SEP}(?i:{PISO})){{0,4}})(?P<cp>{_SEP}(?:(?i:c\.?\s?p\.?)\s*)?{CP}(?![\d]))?"
)
LUGAR = rf"{PALABRA_MAY}(?:[ \t]+(?:de\s+la|de\s+los|de\s+las|del|de|la|el|i)?[ \t]*{PALABRA_MAY}){{0,4}}"
RE_TRAS_DIR = re.compile(rf"^(?:[ \t]*,[ \t]*|[ \t]+)(?:(?:en|de)\s+)?(?P<loc>{LUGAR})(?:[ \t]*\((?P<prov>{LUGAR})\))?")
RE_LUGAR_TRAS_FECHA = re.compile(
    rf"(?:[ \t]*\([ \t]*|,?[ \t]+en[ \t]+)(?P<loc>{LUGAR})(?:[ \t]*\([ \t]*(?P<prov>{LUGAR})[ \t]*\))?"
)
RE_CP_CONTEXTO = re.compile(rf"(?i:\b(?:c\.\s?p\.|cp|c\.p|código\s+postal|cod\.\s*postal))\s*[:.]?\s*(?P<cp>{CP})(?!\d)")
RE_CP_LOC = re.compile(rf"(?<![\d.,/\-])(?P<cp>{CP})\s+(?P<loc>{LUGAR})")


def _limpiar_lugar(t: str) -> str:
    """Quita conectores colgando al final («Talavera de» → «Talavera»)."""
    return re.sub(r"(?:\s+(?:de|del|de la|la|el|los|las))+$", "", t)


def _direcciones(texto: str, minus: bool = False) -> list[_Cand]:
    out: list[_Cand] = []
    encontradas = list(RE_DIRECCION.finditer(texto))
    if minus:
        encontradas += list(RE_DIRECCION_MIN.finditer(texto))
    else:
        # con abreviatura de vía («c/», «avda.») vale aunque el nombre vaya en minúscula
        encontradas += [m for m in RE_DIRECCION_MIN.finditer(texto) if re.fullmatch(VIA_ABREV, m.group("via"), re.I)]
    for m in encontradas:
        via, nombre = m.group("via"), m.group("nombre")
        tiene_num = bool(m.group("num").strip())
        palabras = [p for p in re.findall(rf"[{LET}]+", nombre) if plegar(p) not in CONECTORES_PERSONA]
        if not palabras:
            continue
        if all(plegar(p) in GENERICAS for p in palabras):
            continue
        # «la calle Mayor»: sin número vale si el nombre empieza con mayúscula; si la vía es
        # una palabra común en minúscula sin número, exigimos que el nombre no sea genérico.
        if not tiene_num and via[0].islower() and via.lower() not in {"calle", "avenida", "plaza", "paseo", "ronda", "travesía", "travesia", "carretera", "camino", "glorieta"}:
            continue
        fin = m.end()
        # recorte: no terminar en separador
        while fin > m.start() and texto[fin - 1] in " ,":
            fin -= 1
        out.append(_Cand(m.start(), fin, "DIRECCION", 1))
        # localidad justo detrás
        resto = texto[fin:fin + 120]
        mm = RE_TRAS_DIR.match(resto)
        if mm:
            loc = _limpiar_lugar(mm.group("loc"))
            if plegar(loc.split()[0]) not in GENERICAS:
                ini = fin + mm.start("loc")
                out.append(_Cand(ini, ini + len(loc), "LOCALIDAD", 4))
            if mm.group("prov"):
                prov = _limpiar_lugar(mm.group("prov"))
                ini = fin + mm.start("prov")
                out.append(_Cand(ini, ini + len(prov), "LOCALIDAD", 4))
    for m in RE_CP_CONTEXTO.finditer(texto):
        out.append(_Cand(m.start("cp"), m.end("cp"), "DIRECCION", 1))
    for m in RE_CP_LOC.finditer(texto):
        loc = _limpiar_lugar(m.group("loc"))
        if plegar(loc.split()[0]) in GENERICAS:
            continue
        out.append(_Cand(m.start("cp"), m.end("cp"), "DIRECCION", 1))
        out.append(_Cand(m.start("loc"), m.start("loc") + len(loc), "LOCALIDAD", 4))
    return out


# --------------------------------------------------------------------------------------
# 2. Centros

CENTRO_CLAVES = [
    r"CEIPSO", r"CEIP", r"CPEIP", r"CEPA", r"IESO", r"IES", r"CEE", r"CRA", r"EEI", r"CAID", r"CAD", r"CRPS", r"CRL",
    r"CMSc?", r"CSM", r"CAP", r"CEAS",
    r"(?i:escuela\s+infantil|escuela\s+de\s+educación\s+infantil|escuela|guardería|guarderia)",
    r"(?i:colegio(?:\s+(?:público|publico|concertado|privado))?)",
    r"(?i:instituto(?:\s+de\s+educación\s+secundaria)?)",
    r"(?i:centro\s+de\s+salud\s+mental|centro\s+de\s+salud|centro\s+de\s+día|centro\s+de\s+dia|centro\s+base|"
    r"centro\s+de\s+rehabilitación\s+psicosocial|centro\s+de\s+rehabilitación\s+laboral|centro\s+de\s+rehabilitación|"
    r"centro\s+penitenciario|centro\s+ocupacional|centro\s+de\s+acogida|centro\s+de\s+menores|"
    r"centro\s+de\s+atención\s+primaria|centro\s+de\s+especialidades|centro\s+de\s+mayores|centro\s+educativo|"
    r"centro\s+cultural|centro\s+social|centro\s+cívico|centro\s+civico|centro\s+de\s+atención\s+a\s+la\s+infancia|"
    r"centro\s+de\s+servicios\s+sociales|centro\s+municipal\s+de\s+salud|centro\s+de\s+atención\s+integral)",
    r"(?i:hospital(?:\s+(?:universitario|general|clínico|clinico|comarcal|materno[\s-]infantil|psiquiátrico|psiquiatrico))?)",
    r"(?i:residencia(?:\s+de\s+mayores|\s+de\s+ancianos)?|consultorio(?:\s+local|\s+médico|\s+medico)?|ambulatorio|"
    r"clínica|clinica|parroquia|asociación|asociacion|fundación|fundacion|academia|universidad|piso\s+tutelado|"
    r"vivienda\s+tutelada)",
    r"(?i:centro\s+de\s+saúde|centro\s+de\s+saude|complexo\s+hospitalario(?:\s+universitario)?|centre\s+de\s+salut|"
    r"centre\s+d['’]atenció\s+primària|centre\s+de\s+dia|escola(?:\s+bressol)?|institut|fundació|associació|"
    r"residència|casal)",
    r"(?:Bar|Restaurante|Cafetería|Supermercado|Tienda|Peluquería|Taller|Talleres|Empresa|Grupo|Club|Gimnasio)",
    r"C\.\s?S\.|(?i:c\.\s?s\.)",
]
_CONEC_CENTRO = r"(?:de\s+la|de\s+los|de\s+las|del|de|el|la|los|las|els|les|dels|al|en|do|da|dos|das|polo|pola|d['’]|l['’])"
_ABREV_NOMBRE = r"(?:Dr|Dra|Sta|Sto|Fray|Sor|Hno|Hnos|Ntra|Sra|Pdre)\."
RE_CENTRO = re.compile(
    r"(?<![\w])(?P<clave>" + "|".join(CENTRO_CLAVES) + r")"
    rf"(?P<nombre>(?:[ \t]+(?:{_CONEC_CENTRO}[ \t]+)?(?:{_ABREV_NOMBRE}[ \t]*)?(?:{PALABRA_MAY}|[IVX]{{1,4}}\b|\d{{1,2}}\s+de\s+{PALABRA_MAY}|[A-Z]{{2,}}\b))+)"
)
# Notas en minúscula: «ies torre de los herberos», «c.s. santa ana», «talleres hnos. marquez sl»
_PARADA_MIN = {
    "con", "en", "y", "por", "para", "que", "q", "sin", "a", "al", "desde", "hasta", "pero", "porque", "donde",
    "eso", "es", "esta", "está", "son", "va", "van", "dice", "tiene", "le", "la", "lo", "se", "su", "sus",
}
RE_CENTRO_MIN = re.compile(
    r"(?<![\w])(?P<clave>" + "|".join(CENTRO_CLAVES[:-2]) + r"|(?i:ceipso|ceip|ies|ieso|cepa|cee|csm|cs|c\.\s?s\.|cap))"
    rf"(?P<nombre>(?:[ \t]+(?:{_CONEC_CENTRO}[ \t]+)?(?:[{MIN}]+\.?[ \t]*)?[{LET}][{MIN}·]+)+)"
)
RE_EMPRESA_MIN = re.compile(
    rf"(?P<nombre>(?:[{LET}]+\.?[ \t]+){{1,4}})(?P<suf>s\.?\s?l\.?u?|s\.?\s?a\.?u?|s\.\s?coop\.?)(?![\w])"
)
RE_EMPRESA = re.compile(
    rf"(?P<nombre>{PALABRA_MAY}(?:[ \t]+(?:de\s+la|de\s+los|del|de|do|da|dos|das|y|i)?[ \t]*(?:{PALABRA_MAY}|\d{{1,4}}|[A-Z]{{2,}})){{0,5}}),?[ \t]+"
    r"(?:S\.\s?L\.\s?U\.|S\.\s?L\.|S\.\s?A\.\s?U\.|S\.\s?A\.|S\.\s?Coop\.|SLU\b|SL\b|SA\b|S\.L\b|S\.A\b)"
)
GENERICOS_CENTRO = {plegar(p) for p in "Municipal Municipales Local Comarcal Provincial Regional Público Pública Publico Publica Mental Primaria Social Sociales".split()}


def _linea_en_mayusculas(texto: str, ini: int) -> bool:
    a = texto.rfind("\n", 0, ini) + 1
    b = texto.find("\n", ini)
    linea = texto[a: b if b >= 0 else len(texto)]
    letras = [c for c in linea if c.isalpha()]
    return len(letras) > 8 and all(c.isupper() for c in letras)


def _centros(texto: str, minus: bool = False) -> list[_Cand]:
    out: list[_Cand] = []
    for m in RE_CENTRO.finditer(texto):
        nombre = m.group("nombre")
        # recortar conectores finales
        recorte = re.search(rf"(?:[ \t]+{_CONEC_CENTRO})+[ \t]*$", nombre)
        if recorte:
            nombre = nombre[: recorte.start()]
        palabras = re.findall(rf"{PALABRA_MAY}|[IVX]{{1,4}}\b|[A-Z]{{2,}}\b|\d+", nombre)
        propias = [p for p in palabras if plegar(p) not in GENERICAS and plegar(p) not in GENERICOS_CENTRO]
        if not propias:
            continue
        if _linea_en_mayusculas(texto, m.start()):
            continue  # cabeceras tipo «CENTRO DE SERVICIOS SOCIALES ZONA NORTE»
        out.append(_Cand(m.start(), m.start("nombre") + len(nombre), "CENTRO", 2))
    if minus:
        for m in RE_CENTRO_MIN.finditer(texto):
            ws = list(re.finditer(rf"[{LET}][{LET}·.]*", m.group("nombre")))
            keep = []
            for w in ws:
                if plegar(w.group(0).rstrip(".")) in _PARADA_MIN:
                    break
                keep.append(w)
            while keep and plegar(keep[-1].group(0)) in CONECTORES_PERSONA | {"els", "les", "dels"}:
                keep.pop()
            if not keep or all(plegar(w.group(0)) in GENERICAS for w in keep):
                continue
            out.append(_Cand(m.start(), m.start("nombre") + keep[-1].end(), "CENTRO", 2))
        for m in RE_EMPRESA_MIN.finditer(texto):
            ws = list(re.finditer(rf"[{LET}]+\.?", m.group("nombre")))
            keep = []
            for w in reversed(ws):
                if plegar(w.group(0).rstrip(".")) in _PARADA_MIN | {"de", "del", "empresa"}:
                    break
                keep.insert(0, w)
            if not keep:
                continue
            out.append(_Cand(m.start("nombre") + keep[0].start(), m.end(), "CENTRO", 2))
    for m in RE_EMPRESA.finditer(texto):
        nombre = m.group("nombre")
        palabras = nombre.split()
        # quita palabras genéricas al principio («Empresa», «La»)
        while palabras and plegar(palabras[0]) in GENERICAS:
            palabras.pop(0)
        if not palabras:
            continue
        ini = m.start("nombre") + nombre.index(palabras[0])
        out.append(_Cand(ini, m.end(), "CENTRO", 2))
    return out


# --------------------------------------------------------------------------------------
# 3. Personas por reglas

def _palabras(texto: str):
    return [(m.start(), m.end(), m.group(0)) for m in PALABRA_RE.finditer(texto)]


_CONEC_RACHA = {"de", "del", "la", "los", "las", "i", "da", "do", "dos", "das"}


def _rachas_mayus(texto: str, palabras):
    """Rachas de palabras con mayúscula separadas solo por espacios (permitiendo conectores
    en minúscula entre dos mayúsculas: «María del Carmen», «Juan de la Fuente»)."""
    rachas = []
    i, n = 0, len(palabras)
    while i < n:
        if not _es_mayus(palabras[i][2]):
            i += 1
            continue
        racha = [palabras[i]]
        j = i + 1
        while j < n:
            hueco = texto[racha[-1][1]:palabras[j][0]]
            if not re.fullmatch(r"[ \u00a0]+", hueco):
                break
            w = palabras[j][2]
            if _es_mayus(w):
                racha.append(palabras[j])
                j += 1
                continue
            # conectores en minúscula: solo si les sigue una mayúscula
            k = j
            con = []
            while k < n and plegar(palabras[k][2]) in _CONEC_RACHA and len(con) < 2:
                h = texto[(con[-1] if con else racha[-1])[1]:palabras[k][0]]
                if not re.fullmatch(r"[ \u00a0]+", h):
                    break
                con.append(palabras[k])
                k += 1
            if con and k < n and _es_mayus(palabras[k][2]) and re.fullmatch(r"[ \u00a0]+", texto[con[-1][1]:palabras[k][0]]):
                racha.extend(con)
                racha.append(palabras[k])
                j = k + 1
                continue
            break
        rachas.append(racha)
        i = j
    return rachas


def _titulo_antes(texto: str, ini: int) -> str | None:
    m = TITULO_RE.search(texto[max(0, ini - 12):ini])
    if not m:
        return None
    return _sexo_titulo(m.group(1))


def _valida_apellido(w: str, todo_mayus: bool = False) -> bool:
    p = plegar(w)
    return p not in GENERICAS and p not in PAISES and (todo_mayus or not w.isupper() or len(w) >= 3)


RE_APELLIDOS_NOMBRE = re.compile(
    rf"(?<![\w])(?P<ap>[{MAY}]{{2,}}(?:[ \t]+(?:DE|DEL|DE LA|Y|I)?[ \t]*[{MAY}]{{2,}}){{0,3}}),[ \t]*"
    rf"(?P<nom>(?:M\.?ª\.?[ \t]*)?{PALABRA_MAY}(?:[ \t]+{PALABRA_MAY})?)"
)


def _personas_reglas(texto: str) -> list[_Cand]:
    out: list[_Cand] = []
    for m in RE_APELLIDOS_NOMBRE.finditer(texto):
        nom_txt = m.group("nom")
        mar = re.match(r"M\.?ª\.?\s*", nom_txt)
        nom = nom_txt[mar.end():] if mar else nom_txt
        aps = m.group("ap").split()
        if plegar(nom.split()[0]) not in NOMBRES_SET and not mar:
            continue
        if any(plegar(a) in GENERICAS for a in aps):
            continue
        # el segundo nombre solo si también es nombre de pila («José Antonio»)
        partes_nom = nom.split()
        fin = m.end("nom")
        if len(partes_nom) == 2 and plegar(partes_nom[1]) not in NOMBRES_SET:
            fin = m.end("nom") - len(partes_nom[1]) - 1
            while texto[fin - 1] in " \t":
                fin -= 1
        out.append(_Cand(m.start(), fin, "PERSONA", 3, info={"sexo": None}))
    palabras = _palabras(texto)
    for racha in _rachas_mayus(texto, palabras):
        ws = [w for _, _, w in racha]
        ini_racha = racha[0][0]
        titulo = _titulo_antes(texto, ini_racha)
        # quitar palabras genéricas iniciales («La», «Los», «Familia», «Titular»)
        k = 0
        contexto_familia = False
        while k < len(ws) and (plegar(ws[k]) in GENERICAS or ws[k].isupper()) and plegar(ws[k]) not in NOMBRES_SET:
            if plegar(ws[k]) in {"familia", "los", "las", "hermanos", "matrimonio"}:
                contexto_familia = True
            k += 1
        if k >= len(ws):
            continue
        if k > 0:
            titulo = titulo or _titulo_antes(texto, racha[k][0])
        resto = racha[k:]
        # cortar en la primera palabra que no vale como apellido
        corte = len(resto)
        for idx in range(1, len(resto)):
            w = resto[idx][2]
            if plegar(w) in CONECTORES_PERSONA and (not _es_mayus(w) or plegar(w) in {"el", "al", "ben", "abu", "da", "de", "del"}):
                continue
            if not _valida_apellido(w, resto[0][2].isupper() and len(resto[0][2]) > 1):
                corte = idx
                break
        resto = resto[:corte]
        while resto and plegar(resto[-1][2]) in CONECTORES_PERSONA:
            resto = resto[:-1]
        if not resto:
            continue
        primera = resto[0][2]
        ini, fin = resto[0][0], resto[-1][1]
        antes = texto[max(0, ini - 40):ini]
        if PREFIJOS_NO_PERSONA.search(antes):
            continue
        p0 = plegar(primera)
        inicio_frase = _fin_frase_antes(texto, ini) or k > 0 and _fin_frase_antes(texto, ini_racha)
        if p0 in NOMBRES_SET and not titulo:
            if p0 in NOMBRES_AMBIGUOS and len(resto) == 1:
                # «Domingo y lunes…», «Rosa» sola: solo en mitad de frase y no tras «de»
                if inicio_frase or re.search(r"\bde\s+$", antes):
                    continue
            out.append(_Cand(ini, fin, "PERSONA", 3, info={"sexo": None}))
        elif titulo:
            out.append(_Cand(ini, fin, "PERSONA", 3, info={"sexo": titulo}))
        elif contexto_familia and all(plegar(w) in APELLIDOS_SET for _, _, w in resto if plegar(w) not in CONECTORES_PERSONA):
            out.append(_Cand(ini, fin, "PERSONA", 3, info={"sexo": None}))
    return out


# --------------------------------------------------------------------------------------
# 4. Localidades por contexto

RE_LOC_CONTEXTO = re.compile(
    r"(?i:\b(?:reside|residen|residente|vive|viven|natural|empadronad[oa]s?|domiciliad[oa]s?|localidad|municipio|"
    r"barrio|pueblo|ciudad|pedanía|pedania|distrito|procedente|trasladad[oa]s?|mudad[oa]s?|piso|nacid[oa]s?)"
    r"(?:\s+actualmente)?\s+(?:en|de|a)\s+)(?:(?:la|el)\s+)?"
    rf"(?P<loc>{LUGAR})"
)
# «Comunidad de Madrid», «Junta de Andalucía»: la región no identifica a nadie y se deja.
RE_REGION_ANTES = re.compile(
    r"(?i:\b(?:comunidad(?:\s+autónoma)?|región|regi[oó]n|junta|generalitat|principado|gobierno|diputación|"
    r"diputacion|xunta|govern|consejería|consejeria)(?:\s+provincial)?\s+(?:de\s+(?:la\s+)?|del\s+)?)$"
)
_MUNICIPIOS_ORD = sorted(MUNICIPIOS, key=len, reverse=True)
RE_MUNICIPIO = re.compile(r"(?<![\w])(?:" + "|".join(re.escape(m) for m in _MUNICIPIOS_ORD) + r")(?![\w])")
RE_MUNICIPIO_MIN = re.compile(
    r"(?<![\w])(?:"
    + "|".join(re.escape(plegar(m)) for m in _MUNICIPIOS_ORD if plegar(m) not in MUNICIPIOS_RIESGO_MINUS)
    + r")(?![\w])"
)


def _es_region(texto: str, ini: int) -> bool:
    return bool(RE_REGION_ANTES.search(texto[max(0, ini - 40):ini]))


def _localidades_contexto(texto: str, minus: bool = False) -> list[_Cand]:
    out = []
    for m in RE_LOC_CONTEXTO.finditer(texto):
        loc = _limpiar_lugar(m.group("loc"))
        nucleo = [w for w in loc.split() if plegar(w) not in {"la", "el", "los", "las", "de", "del"}]
        if not nucleo or plegar(loc) in PAISES or plegar(nucleo[0]) in GENERICAS:
            continue
        out.append(_Cand(m.start("loc"), m.start("loc") + len(loc), "LOCALIDAD", 4))
    for m in RE_MUNICIPIO.finditer(texto):
        out.append(_Cand(m.start(), m.end(), "LOCALIDAD", 4))
    if minus:
        plano = plegar(texto)
        for m in RE_MUNICIPIO_MIN.finditer(plano):
            out.append(_Cand(m.start(), m.end(), "LOCALIDAD", 4))
        # «barrio montequinto», «vive en utrera»
        for m in re.finditer(
            rf"(?i:\b(?:barrio|vive\s+en|viven\s+en|reside\s+en|residen\s+en|natural\s+de|pueblo)\s+(?:de\s+)?)(?P<loc>{PALABRA_MIN}(?:\s+(?:de\s+la|del|de)\s+{PALABRA_MIN})?)",
            texto,
        ):
            p = plegar(m.group("loc").split()[0])
            if p in GENERICAS or p in _PARADA_MIN or p in PAISES or p in {"casa", "piso", "alquiler", "calle", "familia"}:
                continue
            out.append(_Cand(m.start("loc"), m.end("loc"), "LOCALIDAD", 4))
    return [c for c in out if not _es_region(texto, c.inicio)]


# --------------------------------------------------------------------------------------
# 3b. Notas escritas en minúscula

def _en_minusculas(texto: str) -> bool:
    """¿El texto está escrito casi todo en minúscula (notas rápidas)? Se mira la primera
    palabra de cada frase o línea."""
    total = mayus = 0
    for m in re.finditer(rf"(?:^|[.!?]\s+|\n\s*)(?:[-•*]\s*)?([{LET}]+)", texto):
        total += 1
        mayus += m.group(1)[0].isupper()
    return total >= 4 and mayus / total < 0.35


_NOMBRES_MINUS = (NOMBRES_SET - NOMBRES_AMBIGUOS - {
    plegar(w) for w in "julio clara blanca paloma marcos angel ángel leo sol mar alba aurora estela ion said ali pau pol "
    "noa flor iris eli max dani jose ana pilar paz luz santiago cristian salvador pastor carmen".split()
}) | {plegar(w) for w in "rocío mercedes encarnación purificación concepción asunción gema celia inés macarena carmen".split()}


def _personas_minus(texto: str) -> list[_Cand]:
    out = []
    palabras = _palabras(texto)
    i, n = 0, len(palabras)
    while i < n:
        a, b, w = palabras[i]
        p = plegar(w)
        titulo = _titulo_antes_min(texto, a)
        if (p in _NOMBRES_MINUS or titulo) and w.islower() and p not in GENERICAS and p not in _PARADA_MIN and len(w) >= 3:
            j = i
            while j + 1 < n and re.fullmatch(r"[ \u00a0]+", texto[palabras[j][1]:palabras[j + 1][0]]):
                q = plegar(palabras[j + 1][2])
                if q in APELLIDOS_SET:
                    j += 1
                    continue
                if q in {"de", "del"} and j + 2 < n and plegar(palabras[j + 2][2]) in APELLIDOS_SET:
                    j += 2
                    continue
                # segundo apellido que no está en la lista: vale si el primero sí estaba y la
                # palabra no parece corriente (ni verbo, ni adverbio, ni palabra de parada)
                if (j > i and plegar(palabras[j][2]) in APELLIDOS_SET and len(q) >= 4 and q not in GENERICAS
                        and q not in _PARADA_MIN and not re.search(r"(?:ar|er|ir|ado|ido|ando|iendo|mente|ción|cion)$", q)):
                    j += 1
                break
            if titulo or p in _NOMBRES_MINUS:
                out.append(_Cand(a, palabras[j][1], "PERSONA", 3, info={"sexo": titulo}))
            i = j + 1
            continue
        i += 1
    return out


def _titulo_antes_min(texto: str, ini: int) -> str | None:
    m = re.search(r"\b(sra|srta|sr\.?ª|sr|dña|d\.?ª|dª|don|doña|dra|dr)\.?\s*$", texto[max(0, ini - 8):ini], re.I)
    if not m:
        return None
    return _sexo_titulo(m.group(1))


# --------------------------------------------------------------------------------------
# 3c. Tablas («Nombre | Parentesco | F. nac.», o columnas separadas por tabuladores)

_ETIQUETAS_COLUMNA = [
    (re.compile(r"(?i)^(?:nombre(?:\s+y\s+apellidos)?|apellidos(?:\s+y\s+nombre)?|persona|familiar|miembro|"
                r"usuari[oa]|titular|menor|hij[oa]s?|progenitor(?:a)?|tutor(?:a)?|contacto\s+de\s+referencia)$"), "PERSONA"),
    (re.compile(r"(?i)^(?:f\.?\s*(?:de\s+)?nac\.?(?:imiento)?|fecha\s+(?:de\s+)?nac(?:imiento|\.)?|nacimiento)$"), "FECHA_NAC"),
    (re.compile(r"(?i)^(?:localidad|municipio|poblaci[oó]n|ciudad|lugar\s+de\s+residencia|lugar\s+de\s+nacimiento)$"), "LOCALIDAD"),
    (re.compile(r"(?i)^(?:direcci[oó]n|domicilio)$"), "DIRECCION"),
    (re.compile(r"(?i)^(?:centro|colegio|centro\s+escolar|centro\s+educativo|instituto)$"), "CENTRO"),
]
_PRIO_TIPO = {"PERSONA": 3, "FECHA_NAC": 0, "LOCALIDAD": 4, "DIRECCION": 4, "CENTRO": 2}
RE_CELDAS = re.compile(r"\t+|[ \t]*\|[ \t]*")


def _celdas(linea: str, base: int):
    out, pos = [], 0
    for m in RE_CELDAS.finditer(linea):
        out.append((base + pos, linea[pos:m.start()]))
        pos = m.end()
    out.append((base + pos, linea[pos:]))
    res = []
    for ini, t in out:
        s = t.strip()
        if s:
            res.append((ini + (len(t) - len(t.lstrip())), s))
        else:
            res.append((ini, ""))
    return res


def _tipo_etiqueta(t: str) -> str | None:
    t = t.strip().rstrip(":").strip()
    for patron, tipo in _ETIQUETAS_COLUMNA:
        if patron.match(t):
            return tipo
    return None


def _celda_valida(tipo: str, t: str, minus: bool = True) -> bool:
    if not t or t in {"-", "—", "–"} or plegar(t) in GENERICAS:
        return False
    palabras = [w for w in re.findall(rf"[{LET}]+", t)]
    if tipo in ("PERSONA", "LOCALIDAD"):
        if all(plegar(w) in GENERICAS or plegar(w) in _PARADA_MIN for w in palabras):
            return False
        if not minus and not any(_es_mayus(w) for w in palabras):
            return False
    if tipo == "FECHA_NAC":
        return bool(re.fullmatch(rf"(?i:{_FECHA})", t))
    if tipo in ("PERSONA", "LOCALIDAD"):
        return bool(re.fullmatch(rf"[{LET}][{LET}'’·.\- ]*", t)) and len(t) >= 3
    return True


def _tablas(texto: str, minus: bool = False) -> list[_Cand]:
    out: list[_Cand] = []
    lineas, pos = [], 0
    for linea in texto.split("\n"):
        lineas.append((pos, linea))
        pos += len(linea) + 1
    columnas: dict[int, str] | None = None
    for base, linea in lineas:
        es_fila = bool(RE_CELDAS.search(linea))
        if not es_fila:
            columnas = None
            # «Localidad: Torrent», «Nombre: Yasmina El Amrani»
            m = re.match(r"^[ \t]*(?:[-•*][ \t]*)?([^:\n]{3,40}?)[ \t]*:[ \t]*(.+?)[ \t.]*$", linea)
            if m:
                tipo = _tipo_etiqueta(m.group(1))
                if tipo in ("PERSONA", "LOCALIDAD", "FECHA_NAC") and _celda_valida(tipo, m.group(2), minus):
                    out.append(_Cand(base + m.start(2), base + m.end(2), tipo, _PRIO_TIPO[tipo]))
            continue
        celdas = _celdas(linea, base)
        tipos = [_tipo_etiqueta(t) for _, t in celdas]
        # cabecera: varias celdas, al menos una reconocida y ninguna con cifras
        if len(celdas) >= 2 and any(tipos) and not any(ch.isdigit() for _, t in celdas for ch in t) and sum(
            1 for _, t in celdas if len(t.split()) <= 4) == len(celdas):
            # ¿par etiqueta | valor? («Localidad | Torrent») → no es cabecera
            if not (len(celdas) == 2 and tipos[0] and not tipos[1] and celdas[1][1]):
                columnas = {k: t for k, t in enumerate(tipos) if t}
                continue
        # par etiqueta | valor
        if len(celdas) >= 2 and tipos[0]:
            ini, t = celdas[1]
            if _celda_valida(tipos[0], t, minus):
                out.append(_Cand(ini, ini + len(t), tipos[0], _PRIO_TIPO[tipos[0]]))
            continue
        if columnas:
            for k, tipo in columnas.items():
                if k < len(celdas):
                    ini, t = celdas[k]
                    if _celda_valida(tipo, t, minus):
                        out.append(_Cand(ini, ini + len(t), tipo, _PRIO_TIPO[tipo]))
    return out


# --------------------------------------------------------------------------------------
# 5-7. NER

def _ner(texto: str) -> tuple[list[_Cand], object]:
    analizador, motor = cargar_motor()
    artefactos = motor.process_text(texto, "es")
    resultados = analizador.analyze(
        text=texto, language="es", entities=["PERSON", "LOCATION", "ORGANIZATION"], nlp_artifacts=artefactos
    )
    doc = artefactos.tokens
    out: list[_Cand] = []
    for r in resultados:
        tipo = {"PERSON": "PERSONA", "LOCATION": "LOCALIDAD", "ORGANIZATION": "CENTRO"}[r.entity_type]
        c = _limpiar_ner(texto, r.start, r.end, tipo, doc)
        if c:
            out.append(c)
    return out, doc


_POS_NO_NOMBRE = {"VERB", "AUX", "ADV", "SCONJ", "CCONJ", "ADP", "DET", "PRON", "INTJ"}


def _limpiar_ner(texto: str, ini: int, fin: int, tipo: str, doc=None) -> _Cand | None:
    frag = texto[ini:fin]
    # no cruzar líneas ni celdas
    if re.search(r"[\n\t|]", frag):
        partes = re.split(r"[\n\t|]", frag)
        # quedarse con el trozo más largo
        mejor = max(partes, key=len)
        ini = ini + frag.index(mejor)
        fin = ini + len(mejor)
        frag = mejor
    ws = [(m.start() + ini, m.end() + ini, m.group(0)) for m in PALABRA_RE.finditer(frag)]
    # quitar por delante: títulos, artículos, genéricas, minúsculas
    while ws and (
        not _es_mayus(ws[0][2])
        or plegar(ws[0][2]) in GENERICAS
        or plegar(ws[0][2]) in TITULOS_F | TITULOS_M
        or (ws[0][2].isupper() and len(ws[0][2]) > 1 and plegar(ws[0][2]) not in NOMBRES_SET)
    ):
        ws.pop(0)
    # a principio de frase, un verbo o adverbio con mayúscula que el NER pega al nombre («Acude Carmen
    # Ortega», «Después López Ruiz»): fuera, salvo que sea un nombre o apellido conocido. Solo esas
    # categorías: un nombre poco común que spaCy toma por sustantivo no se pierde.
    while (len(ws) > 1 and doc is not None and _fin_frase_antes(texto, ws[0][0])
           and plegar(ws[0][2]) not in NOMBRES_SET and plegar(ws[0][2]) not in APELLIDOS_SET):
        tok = _token_en(doc, ws[0][0])
        if tok is None or tok.pos_ not in _POS_NO_NOMBRE:
            break
        ws.pop(0)
    while ws and (not _es_mayus(ws[-1][2]) or plegar(ws[-1][2]) in GENERICAS or ws[-1][2].isupper() and len(ws[-1][2]) > 3):
        ws.pop()
    if not ws:
        return None
    ini, fin = ws[0][0], ws[-1][1]
    caps = [w for _, _, w in ws if _es_mayus(w)]
    if not caps or all(plegar(w) in GENERICAS for w in caps):
        return None
    if any(c.isdigit() for c in texto[ini:fin]):
        return None
    pl = plegar(texto[ini:fin])
    if pl in PAISES or pl in GENERICAS:
        return None
    if tipo == "CENTRO":
        # ORG del NER: solo nombres cortos sin palabras corrientes en minúscula; muchos ORG
        # son organismos públicos genéricos («Agencia para la Reeducación…»)
        propias = [w for w in caps if plegar(w) not in GENERICAS and plegar(w) not in GENERICOS_CENTRO]
        minus = [w for _, _, w in ws if not _es_mayus(w) and plegar(w) not in CONECTORES_PERSONA]
        if len(propias) < 1 or len(ws) < 2 or minus or len(ws) > 5:
            return None
    if tipo == "LOCALIDAD" and (_es_region(texto, ini) or RE_REGION_ANTES.search(texto[ini:fin].split()[0] + " ")):
        return None
    if any(len(w) <= 2 and _es_mayus(w) and texto[e:e + 1] == "." for _, e, w in ws):
        return None  # «T.S. Programa»: abreviaturas
    # palabra suelta a principio de frase que spaCy no ve como nombre propio → fuera
    if len(ws) == 1 and doc is not None:
        tok = _token_en(doc, ini)
        p = plegar(ws[0][2])
        if tok is not None and tok.pos_ != "PROPN" and p not in NOMBRES_SET and p not in APELLIDOS_SET:
            return None
        if _fin_frase_antes(texto, ini) and p in NOMBRES_AMBIGUOS:
            return None
        if len(ws[0][2]) < 3:
            return None
    return _Cand(ini, fin, tipo, {"PERSONA": 5, "LOCALIDAD": 6, "CENTRO": 7}[tipo], recortable=True)


def _token_en(doc, pos: int):
    for t in doc:
        if t.idx == pos:
            return t
        if t.idx > pos:
            break
    return None


# --------------------------------------------------------------------------------------
# 9. Siempre tapar

def _siempre_tapar(texto: str, lista: list[str]) -> list[_Cand]:
    out = []
    plano = plegar(texto)
    for termino in lista or []:
        t = plegar(termino.strip())
        if not t:
            continue
        patron = r"(?<![\w])" + r"\s+".join(re.escape(x) for x in t.split()) + r"(?![\w])"
        for m in re.finditer(patron, plano):
            out.append(_Cand(m.start(), m.end(), "OTRO", 9))
    return out


# --------------------------------------------------------------------------------------
# Resolución de solapes

def _resolver(cands: list[_Cand], texto: str, ya: list[_Cand] | None = None) -> list[_Cand]:
    aceptados: list[_Cand] = list(ya or [])
    ocupado = bytearray(len(texto))
    for c in aceptados:
        ocupado[c.inicio:c.fin] = b"\x01" * (c.fin - c.inicio)
    for c in sorted(cands, key=lambda c: (c.prio, -(c.fin - c.inicio), c.inicio)):
        if c.fin <= c.inicio:
            continue
        if not any(ocupado[c.inicio:c.fin]):
            aceptados.append(c)
            ocupado[c.inicio:c.fin] = b"\x01" * (c.fin - c.inicio)
            continue
        if not c.recortable:
            continue
        # recortar a los trozos libres
        i = c.inicio
        while i < c.fin:
            if ocupado[i]:
                i += 1
                continue
            j = i
            while j < c.fin and not ocupado[j]:
                j += 1
            r = _limpiar_ner(texto, i, j, c.tipo)
            if r and not any(ocupado[r.inicio:r.fin]):
                r.prio = c.prio
                r.recortable = False
                aceptados.append(r)
                ocupado[r.inicio:r.fin] = b"\x01" * (r.fin - r.inicio)
            i = j
    return sorted(aceptados, key=lambda c: c.inicio)


# --------------------------------------------------------------------------------------
# 8. Propagación

def unidades_persona(texto: str) -> list[str]:
    """Parte un nombre en unidades: «Karim El Idrissi» → [«Karim», «El Idrissi»];
    «María del Carmen López» → [«María del Carmen», «López»]."""
    ws = texto.split()
    unidades: list[str] = []
    pend: list[str] = []
    for w in ws:
        if plegar(w) in CONECTORES_PERSONA:
            pend.append(w)
            continue
        unidades.append(" ".join(pend + [w]))
        pend = []
    if pend and unidades:
        unidades[-1] += " " + " ".join(pend)
    return unidades


def partes_persona(texto: str, titulo: bool = False) -> tuple[str | None, list[str]]:
    """(nombre de pila o None, [apellidos]) de una mención de persona."""
    if "," in texto:  # «MORENO GARCÍA, José Antonio»
        ap, _, nom = texto.partition(",")
        nom = re.sub(r"^\s*M\.?ª\.?\s*", "María ", nom).strip()
        return (nom or None), unidades_persona(ap)
    texto = re.sub(r"^\s*M\.?ª\.?\s*", "María ", texto)
    texto = re.sub(r"^(?:\s*[A-Za-zÁÉÍÓÚáéíóú]\.\s?)+", "", texto)  # iniciales: «j. a. moreno»
    u = unidades_persona(texto)
    if not u:
        return None, []
    p0 = plegar(u[0])
    es_nombre = p0 in NOMBRES_SET
    es_apellido = p0 in APELLIDOS_SET
    if titulo and len(u) == 1 and (es_apellido or not es_nombre):
        return None, u
    if len(u) == 1:
        return (u[0], []) if (es_nombre or not es_apellido) else (None, u)
    if es_apellido and not es_nombre:
        return None, u
    # nombre compuesto: «José Luis», «María del Carmen», «Ana Belén»
    p1 = plegar(u[1].split()[-1])
    if p1 in NOMBRES_SET and p1 not in APELLIDOS_SET:
        return u[0] + " " + u[1], u[2:]
    return u[0], u[1:]


# Nombres y apellidos que en minúscula son palabras corrientes: no se propagan en minúscula
# salvo con una pista (iniciales o tratamiento delante).
_COMUNES_MINUS = NOMBRES_AMBIGUOS | {
    plegar(w) for w in """moreno rubio blanco castillo rey león leon lobo cruz prieto delgado calvo bravo pastor franco
    nieto gallego guerra mesa plaza vega cano rico bueno caballero campos flores soto mora ríos rios santos montes
    cuesta sierra peña parra iglesias molina palacios arenas pozo prado roca salas toledo valle rosales cordero
    cuadrado duque crespo ramos torres medina hidalgo merino pardo rojas redondo serrano vera cabello barrios luna
    sol mar alba marcos tomás tomas santiago pascual esteban lucas manzano romero carrasco herrero ferrer sastre
    zapatero vidal casado moral leal marqués marques conde blanca clara salvador domingo angel ángel julio""".split()
}
RE_INICIALES_ANTES = re.compile(r"(?:(?<![\w])[A-Za-zÁÉÍÓÚáéíóú]\.\s?){1,3}$|(?:M\.?ª\.?)\s?$")


def _minuscula_segura(w: str) -> bool:
    p = plegar(w)
    return len(p) >= 4 and p not in _COMUNES_MINUS and p not in GENERICAS and p not in _PARADA_MIN


def _extender_iniciales(texto: str, cands: list[_Cand]) -> None:
    """«J. A. Moreno», «r. vidal», «M.ª Carmen»: las iniciales van con la persona."""
    for c in cands:
        if c.tipo != "PERSONA":
            continue
        m = RE_INICIALES_ANTES.search(texto[max(0, c.inicio - 10):c.inicio])
        if not m:
            continue
        ini = c.inicio - (len(texto[max(0, c.inicio - 10):c.inicio]) - m.start())
        trozo = texto[ini:c.inicio].strip()
        if re.fullmatch(r"(?i:d|sr|sra|dr|dra)\.", trozo):
            continue  # «D. Antonio»: tratamiento, no inicial
        if any(o is not c and o.inicio < c.inicio and o.fin > ini for o in cands):
            continue
        c.inicio = ini


def _propagar(texto: str, aceptados: list[_Cand], minus: bool = False) -> list[_Cand]:
    fichas_persona: set[str] = set()
    lugares: set[str] = set()
    for c in aceptados:
        frag = texto[c.inicio:c.fin]
        if c.tipo == "PERSONA":
            for u in unidades_persona(frag):
                for w in u.split():
                    if plegar(w) not in CONECTORES_PERSONA and len(w) >= 3 and (_es_mayus(w) or minus):
                        if minus and (plegar(w) in GENERICAS or plegar(w) in _PARADA_MIN):
                            continue
                        fichas_persona.add(w)
        elif c.tipo == "LOCALIDAD":
            lugares.add(frag)
    out: list[_Cand] = []
    if fichas_persona:
        formas = fichas_persona | {w.upper() for w in fichas_persona} | {w[:1].upper() + w[1:] for w in fichas_persona}
        alt = "|".join(sorted((re.escape(w) for w in formas), key=len, reverse=True))
        pat = re.compile(
            rf"(?<![\w])(?:{alt})(?:\s+(?:(?:de|del|El|Al)\s+)?(?:{alt}))*(?![\w])", re.IGNORECASE if minus else 0
        )
        for m in pat.finditer(texto):
            antes = texto[max(0, m.start() - 40):m.start()]
            if PREFIJOS_NO_PERSONA.search(antes):
                continue
            sexo = _titulo_antes(texto, m.start())
            out.append(_Cand(m.start(), m.end(), "PERSONA", 8, info={"sexo": sexo}))
        if not minus:
            seguras = {w.lower() for w in fichas_persona if _minuscula_segura(w)}
            todas = {w.lower() for w in fichas_persona}
            if todas:
                alt_t = "|".join(sorted((re.escape(w) for w in todas), key=len, reverse=True))
                pat_min = re.compile(rf"(?<![\w])(?:{alt_t})(?:\s+(?:(?:de|del)\s+)?(?:{alt_t}))*(?![\w])")
                for m in pat_min.finditer(texto):
                    palabras_m = m.group(0).split()
                    antes = texto[max(0, m.start() - 12):m.start()]
                    con_pista = bool(RE_INICIALES_ANTES.search(antes) or _titulo_antes_min(texto, m.start()))
                    if con_pista or all(w in seguras or w in {"de", "del"} for w in palabras_m):
                        out.append(_Cand(m.start(), m.end(), "PERSONA", 8, info={"sexo": _titulo_antes_min(texto, m.start())}))
    for lugar in lugares | {x.upper() for x in lugares}:
        for m in re.finditer(rf"(?<![\w]){re.escape(lugar)}(?![\w])", texto, re.IGNORECASE if minus else 0):
            if not _es_region(texto, m.start()):
                out.append(_Cand(m.start(), m.end(), "LOCALIDAD", 8))
    return out


_TIPOS_FLEX = {"DNI", "NIE", "TELEFONO", "IBAN", "NSS", "EXPEDIENTE"}


def _patron_valor(tipo: str, valor: str) -> re.Pattern | None:
    """Patrón de las demás apariciones de un valor ya detectado. Formatos fijos: los mismos
    caracteres con o sin separadores entre ellos (como al restaurar), sin distinguir mayúsculas;
    lo demás (nombres, centros, direcciones…), tal cual, con espacios flexibles."""
    if tipo in _TIPOS_FLEX:
        alnum = [c for c in valor if c.isalnum()]
        if len(alnum) < 5:
            return None
        return re.compile(r"(?<![\w])" + r"[\s.\-/]?".join(re.escape(c) for c in alnum) + r"(?![\w])",
                          re.IGNORECASE)
    piezas = valor.split()
    if len("".join(piezas)) < 3:
        return None
    return re.compile(r"(?<![\w])" + r"\s+".join(re.escape(x) for x in piezas) + r"(?![\w])")


def _propagar_valores(texto: str, aceptados: list[_Cand]) -> list[_Cand]:
    """Cada valor ya detectado, de cualquier tipo, en todas sus demás apariciones: un expediente
    suelto en una celda («REF → SS-2024/00871») no se detecta solo, pero es el mismo dato que el
    «Expediente SS-2024/00871» de más arriba. Lo que ya está tapado (aunque sea por un hallazgo
    más largo) no se toca: _resolver solo pone estos donde queda libre."""
    out: list[_Cand] = []
    vistos: set[tuple[str, str]] = set()
    for c in sorted(aceptados, key=lambda c: -(c.fin - c.inicio)):
        valor = texto[c.inicio:c.fin]
        if (c.tipo, valor) in vistos:
            continue
        vistos.add((c.tipo, valor))
        patron = _patron_valor(c.tipo, valor)
        if patron is None:
            continue
        for m in patron.finditer(texto):
            if m.start() == c.inicio:
                continue
            if c.tipo == "LOCALIDAD" and _es_region(texto, m.start()):
                continue
            info = {"sexo": _titulo_antes(texto, m.start())} if c.tipo == "PERSONA" else dict(c.info)
            out.append(_Cand(m.start(), m.end(), c.tipo, 8, info=info))
    return out


# --------------------------------------------------------------------------------------
# Agrupación en Datos

def _clave(tipo: str, t: str) -> str:
    if tipo in {"DNI", "IBAN", "NSS", "EXPEDIENTE"}:
        return re.sub(r"[^0-9a-z]", "", plegar(t))
    if tipo == "TELEFONO":
        d = re.sub(r"\D", "", t)
        if d.startswith("0034"):
            d = d[4:]
        elif d.startswith("34") and len(d) == 11:
            d = d[2:]
        return d
    if tipo == "FECHA_NAC":
        return re.sub(r"\s+", " ", plegar(t))
    return re.sub(r"\s+", " ", plegar(t)).strip()


@dataclass
class _Persona:
    nombre: str | None
    apellidos: list[str]
    sexo: str | None
    menciones: list[int]  # índices de candidatos


def _p(xs: list[str]) -> list[str]:
    return [plegar(x) for x in xs]


def _agrupar_personas(texto: str, cands: list[_Cand]) -> dict[int, int]:
    """Agrupa las menciones de persona. Devuelve índice de candidato → índice de grupo.

    Regla (conservadora: ante la duda, no fusiona; el dato se tapa igual, solo que como
    persona aparte):
    1. Menciones completas (nombre + apellidos): se funden si el nombre coincide y los
       apellidos de una son prefijo de los de la otra («Laura Pérez» ⊂ «Laura Pérez Gómez»).
       Si una forma corta encaja en dos personas distintas, queda aparte.
    2. Nombre de pila solo («Laura»): va con la única persona con ese nombre; si hay varias o
       ninguna, forma su propio grupo (todas las «Laura» sueltas juntas).
    3. Apellidos solos («Sra. Pérez», «Ruiz Pérez», «Navarro»): van con la única persona cuyos
       apellidos empiezan por ellos; si no hay ninguna, con la única que los contenga en
       cualquier posición. «Ruiz» o «Ruiz Pérez» con dos hermanos «Daniel Ruiz Pérez» y
       «Sara Ruiz Pérez» → aparte. Con tratamiento (Sr., Sra., Sr.ª, D., Dña.…) solo cuentan
       las personas de sexo compatible, y si aún quedan varias, la única que ya haya salido
       antes en el texto («Sergio Domínguez Prieto… el Sr. Domínguez… su hermano Óscar
       Domínguez Prieto» → Sergio). Dos hermanos presentados antes que el «Sr.» → aparte.
    """
    personas: list[_Persona] = []
    asignacion: dict[int, int] = {}
    completas, nombres_solos, apellidos_solos = [], [], []

    def _primera(p: _Persona) -> int:
        return min((cands[m].inicio for m in p.menciones), default=len(texto))

    for i, c in enumerate(cands):
        if c.tipo != "PERSONA":
            continue
        frag = texto[c.inicio:c.fin]
        sexo_t = (c.info.get("sexo") if c.info else None) or _titulo_antes(texto, c.inicio)
        nombre, apellidos = partes_persona(frag, titulo=bool(sexo_t))
        if nombre and apellidos:
            completas.append((i, nombre, apellidos, sexo_t))
        elif nombre:
            nombres_solos.append((i, nombre, sexo_t))
        else:
            apellidos_solos.append((i, apellidos, sexo_t))

    completas.sort(key=lambda x: -len(x[2]))
    for i, nombre, apellidos, sexo_t in completas:
        compatibles = [
            k for k, p in enumerate(personas)
            if p.nombre and (plegar(p.nombre) == plegar(nombre) or mismo_nombre_de_pila(nombre, p.nombre)
                             or mismo_nombre_de_pila(p.nombre, nombre))
            and (_p(p.apellidos[: len(apellidos)]) == _p(apellidos) or _p(apellidos[: len(p.apellidos)]) == _p(p.apellidos))
        ]
        if len(compatibles) == 1:
            p = personas[compatibles[0]]
            if len(apellidos) > len(p.apellidos):
                p.apellidos = apellidos
            p.menciones.append(i)
            asignacion[i] = compatibles[0]
        else:
            personas.append(_Persona(nombre, apellidos, sexo_de(nombre) or sexo_t, [i]))
            asignacion[i] = len(personas) - 1

    sueltos: dict[str, int] = {}
    for i, nombre, sexo_t in nombres_solos:
        compatibles = [k for k, p in enumerate(personas) if p.nombre and p.apellidos and plegar(p.nombre) == plegar(nombre)]
        if not compatibles:  # «Manolo» → «Manuel Ortega», «José» → «José Luis Ruiz»
            compatibles = [
                k for k, p in enumerate(personas) if p.nombre and p.apellidos and mismo_nombre_de_pila(nombre, p.nombre)
            ]
        if len(compatibles) == 1:
            personas[compatibles[0]].menciones.append(i)
            asignacion[i] = compatibles[0]
            continue
        clave = "N:" + plegar(nombre)
        if clave not in sueltos:
            personas.append(_Persona(nombre, [], sexo_de(nombre) or sexo_t, []))
            sueltos[clave] = len(personas) - 1
        personas[sueltos[clave]].menciones.append(i)
        asignacion[i] = sueltos[clave]

    for i, apellidos, sexo_t in apellidos_solos:
        ap = _p(apellidos)
        base = [k for k, p in enumerate(personas) if p.nombre and p.apellidos]
        cands_k = [k for k in base if _p(personas[k].apellidos[: len(ap)]) == ap]
        if not cands_k:
            cands_k = [
                k for k in base
                if any(_p(personas[k].apellidos[j:j + len(ap)]) == ap for j in range(len(personas[k].apellidos)))
            ]
        if sexo_t:
            # con tratamiento, solo personas de sexo compatible («Sr. Pérez» no es «Laura Pérez»)
            cands_k = [k for k in cands_k if personas[k].sexo in (sexo_t, None)]
            if len(cands_k) > 1:
                # «el Sr. Domínguez» remite a quien ya se ha presentado antes en el texto: si
                # solo una de las candidatas ha salido antes, es ella («Óscar Domínguez», el
                # hermano que aparece después, no cuenta); si son varias, sigue ambiguo.
                previas = [k for k in cands_k if _primera(personas[k]) < cands[i].inicio]
                if len(previas) == 1:
                    cands_k = previas
        if len(cands_k) == 1:
            personas[cands_k[0]].menciones.append(i)
            asignacion[i] = cands_k[0]
            continue
        clave = "A:" + " ".join(ap)
        if clave not in sueltos:
            personas.append(_Persona(None, apellidos, sexo_t, []))
            sueltos[clave] = len(personas) - 1
        personas[sueltos[clave]].menciones.append(i)
        asignacion[i] = sueltos[clave]
    return asignacion


def _agrupar(texto: str, cands: list[_Cand]) -> tuple[list[Hallazgo], list[Dato]]:
    grupos_persona = _agrupar_personas(texto, cands)
    clave_de: dict[int, tuple] = {}
    for i, c in enumerate(cands):
        if c.tipo == "PERSONA":
            clave_de[i] = ("PERSONA", grupos_persona[i])
        else:
            clave_de[i] = (c.tipo, _clave(c.tipo, texto[c.inicio:c.fin]))
    # ids por orden de primera aparición
    orden: list[tuple] = []
    for i in sorted(range(len(cands)), key=lambda i: cands[i].inicio):
        if clave_de[i] not in orden:
            orden.append(clave_de[i])
    ids = {k: f"d{n + 1}" for n, k in enumerate(orden)}
    hallazgos = []
    miembros: dict[tuple, list[str]] = {k: [] for k in orden}
    for i in sorted(range(len(cands)), key=lambda i: cands[i].inicio):
        c = cands[i]
        t = texto[c.inicio:c.fin]
        hallazgos.append(Hallazgo(c.inicio, c.fin, t, c.tipo, ids[clave_de[i]]))
        miembros[clave_de[i]].append(t)
    datos = []
    for k in orden:
        textos = miembros[k]
        variantes: list[str] = []
        for t in textos:
            if t not in variantes:
                variantes.append(t)
        if k[0] == "PERSONA":
            valor = max(variantes, key=lambda v: (not v.isupper(), not v.islower(), len(unidades_persona(v)), len(v)))
        else:
            # la primera forma escrita con normalidad (no la de una cabecera en mayúsculas)
            valor = next((t for t in textos if not (t.isupper() and any(c.isalpha() for c in t))), textos[0])
        variantes.sort(key=lambda v: (v != valor, -len(v)))
        datos.append(Dato(ids[k], k[0], valor, variantes, len(textos)))
    return hallazgos, datos


# --------------------------------------------------------------------------------------
# API

def detectar(texto: str, siempre_tapar: list[str] = []) -> tuple[list[Hallazgo], list[Dato]]:
    minus = _en_minusculas(texto)
    cands: list[_Cand] = []
    cands += _formato_fijo(texto)
    cands += _direcciones(texto, minus)
    cands += _centros(texto, minus)
    cands += _tablas(texto, minus)
    cands += _personas_reglas(texto)
    if minus:
        cands += _personas_minus(texto)
    cands += _localidades_contexto(texto, minus)
    ner, _doc = _ner(texto)
    cands += ner
    # «Siempre tapar» lo pide el usuario: gana a lo demás, salvo que ya quede dentro de otro
    # hallazgo más largo (entonces se tapa igual, con el tipo de ese hallazgo).
    for c in _siempre_tapar(texto, siempre_tapar):
        if not any(o.inicio <= c.inicio and c.fin <= o.fin and (o.fin - o.inicio) > (c.fin - c.inicio) for o in cands):
            c.prio = -1
            cands.append(c)
    aceptados = _resolver(cands, texto)
    aceptados = _resolver(_propagar(texto, aceptados, minus), texto, ya=aceptados)
    aceptados = _resolver(_propagar_valores(texto, aceptados), texto, ya=aceptados)
    _extender_iniciales(texto, aceptados)
    return _agrupar(texto, aceptados)
