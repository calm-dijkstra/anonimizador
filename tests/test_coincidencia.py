"""Detección del informe de origen con informes parecidos y respuestas reescritas."""

from anonimizador.coincidencia import InformeRef, etiquetas_en, puntuar

# --- Informes del historial (todo inventado) -------------------------------------------

VISITA_A = """Informe de visita a domicilio

Nº de expediente: [EXPEDIENTE_1]. Fecha de la visita: 10 de noviembre de 2026. Profesional: trabajadora social del [CENTRO_1].

Unidad familiar

Titular: [PERSONA_1], nacida el [FECHA_NAC_1], con DNI [DNI_1]. Teléfono [TELEFONO_1]; correo [CORREO_1]. Domicilio: [DIRECCION_1], [LOCALIDAD_1].

Convive con su pareja, [PERSONA_2] (NIE [DNI_2], teléfono [TELEFONO_2]), y con los dos hijos de [PERSONA_1]: [PERSONA_3], nacido el [FECHA_NAC_2], y [PERSONA_4], nacida el [FECHA_NAC_3]. Los dos están escolarizados en el [CENTRO_2].

Desarrollo de la visita

La visita se hace a petición del [CENTRO_2], que comunica faltas de asistencia de [PERSONA_3] durante octubre. Nos recibe [PERSONA_1], que se muestra colaboradora. La familia lleva tres años en [LOCALIDAD_1]. La vivienda es un piso de alquiler de dos habitaciones, con humedades en el dormitorio de los menores.

Situación económica

Ingresos: subsidio por desempleo de [PERSONA_1] (480 €/mes) y trabajos temporales de [PERSONA_2] en el campo. El alquiler es de 390 €/mes y refiere deudas con la compañía de la luz. En septiembre pidió una ayuda de emergencia en el [CENTRO_1].

Salud

[PERSONA_1] está en tratamiento por ansiedad en el [CENTRO_3]. [PERSONA_4] tiene asma y usa inhalador. La abuela materna, [PERSONA_5], se queda con los niños por las tardes.

Valoración y propuesta

Situación de vulnerabilidad económica sin indicadores de desprotección grave. Se propone tramitar ayuda para suministros y hacer seguimiento con el colegio sobre la asistencia de [PERSONA_3]. Próxima visita en diciembre."""

ETIQ_A = ["[EXPEDIENTE_1]", "[CENTRO_1]", "[PERSONA_1]", "[FECHA_NAC_1]", "[DNI_1]", "[TELEFONO_1]", "[CORREO_1]",
          "[DIRECCION_1]", "[LOCALIDAD_1]", "[PERSONA_2]", "[DNI_2]", "[TELEFONO_2]", "[PERSONA_3]", "[FECHA_NAC_2]",
          "[PERSONA_4]", "[FECHA_NAC_3]", "[CENTRO_2]", "[CENTRO_3]", "[PERSONA_5]"]

# Misma plantilla, otra familia
VISITA_B = """Informe de visita a domicilio

Nº de expediente: [EXPEDIENTE_1]. Fecha de la visita: 28 de octubre de 2026. Profesional: trabajadora social del [CENTRO_1].

Unidad familiar

Titular: [PERSONA_1], nacido el [FECHA_NAC_1], con DNI [DNI_1]. Teléfono [TELEFONO_1]. Domicilio: [DIRECCION_1], [LOCALIDAD_1].

Vive con su madre, [PERSONA_2], de 78 años, que tiene reconocido un grado II de dependencia.

Desarrollo de la visita

La visita se hace a petición del propio titular, que pide información sobre el servicio de ayuda a domicilio. Nos recibe en la cocina. La vivienda es una casa de planta baja en propiedad, con barreras arquitectónicas en el baño.

Situación económica

Ingresos: pensión de viudedad de [PERSONA_2] (720 €/mes) y prestación por desempleo del titular. No refiere deudas.

Salud

[PERSONA_2] tiene movilidad reducida y usa andador. El titular está en seguimiento en el [CENTRO_2] por diabetes.

Valoración y propuesta

Situación de sobrecarga del cuidador principal. Se propone tramitar el servicio de ayuda a domicilio y adaptar el baño. Próxima visita en enero."""

ETIQ_B = ["[EXPEDIENTE_1]", "[CENTRO_1]", "[PERSONA_1]", "[FECHA_NAC_1]", "[DNI_1]", "[TELEFONO_1]",
          "[DIRECCION_1]", "[LOCALIDAD_1]", "[PERSONA_2]", "[CENTRO_2]"]

# Misma familia que A, otro informe que repite parte del contenido y las mismas etiquetas
SEGUIMIENTO_C = """Seguimiento caso escolar

Acude [PERSONA_1] a la reunión en el [CENTRO_1] por las faltas de asistencia de [PERSONA_2] durante octubre. [PERSONA_1] se muestra colaboradora. La tutora, [PERSONA_3], indica que [PERSONA_2] ha mejorado en lectura.

Se acuerda hacer seguimiento con el colegio sobre la asistencia de [PERSONA_2] y revisar en diciembre."""

ETIQ_C = ["[PERSONA_1]", "[CENTRO_1]", "[PERSONA_2]", "[PERSONA_3]"]

# Seudónimos: misma familia que A pero con nombres inventados
PROPUESTA_D = """Propuesta de ayuda de emergencia

Carmen Ortega Ruiz, vecina de Villamar de Arriba, solicita una ayuda de emergencia para hacer frente a la factura de la luz. Carmen vive con sus dos hijos y su pareja, Karim Benali. Los ingresos de la unidad familiar no superan el umbral fijado por la ordenanza.

Desde el CEAS Villamar se propone conceder 300 € para suministros, con cargo a la partida de emergencia social."""

SEUD_D = ["Carmen Ortega Ruiz", "Karim Benali", "Villamar de Arriba", "CEAS Villamar"]

# Misma plantilla que D, otra persona con seudónimos propios
PROPUESTA_E = """Propuesta de ayuda de emergencia

Ramón Iglesias Vela, vecino de Robledo del Monte, solicita una ayuda de emergencia para hacer frente al pago del alquiler. Ramón vive solo desde el fallecimiento de su mujer. Los ingresos de la unidad familiar no superan el umbral fijado por la ordenanza.

Desde el CEAS Robledo se propone conceder 450 € para alquiler, con cargo a la partida de emergencia social."""

SEUD_E = ["Ramón Iglesias Vela", "Robledo del Monte", "CEAS Robledo"]


def _historial():
    return [
        InformeRef("A", "Informe visita 10-11.docx", "2026-11-10T13:05:00", VISITA_A, ETIQ_A, "etiquetas"),
        InformeRef("B", "Informe visita 28-10.docx", "2026-10-29T10:05:00", VISITA_B, ETIQ_B, "etiquetas"),
        InformeRef("C", "Seguimiento caso escolar.docx", "2026-11-15T12:30:00", SEGUIMIENTO_C, ETIQ_C, "etiquetas"),
        InformeRef("D", "Propuesta ayuda emergencia.md", "2026-10-22T13:50:00", PROPUESTA_D, SEUD_D, "seudonimos"),
        InformeRef("E", "Propuesta ayuda alquiler.md", "2026-10-20T09:00:00", PROPUESTA_E, SEUD_E, "seudonimos"),
    ]


# --- Respuestas de la IA ----------------------------------------------------------------

REESCRITA_A = """# Informe de visita domiciliaria

Expediente: [EXPEDIENTE_1]. Visita realizada el 10 de noviembre de 2026 por la trabajadora social de [CENTRO_1].

## Unidad familiar

La titular, [PERSONA_1] (nacida el [FECHA_NAC_1], DNI [DNI_1]), vive en [DIRECCIÓN_1], [LOCALIDAD_1]. Teléfono de contacto: [TELÉFONO_1]; correo: [CORREO_1].

Convive con su pareja, [PERSONA_2], y con sus dos hijos: [PERSONA_3], de 10 años, y [PERSONA_4], de 7 años, ambos escolarizados en [CENTRO_2].

## Desarrollo de la visita

La visita se realiza a petición de [CENTRO_2] por las faltas de asistencia de [PERSONA_3] en octubre. Se acuerda coordinar el seguimiento con [PERSONA_6], tutora del menor. [PERSONA_1] se muestra colaboradora. La vivienda, en alquiler, presenta humedades en el dormitorio de los menores.

## Situación económica

Los ingresos proceden del subsidio por desempleo de [PERSONA_1] (480 €/mes) y de trabajos agrícolas temporales de [PERSONA_2]. El alquiler asciende a 390 €/mes y hay deudas de suministro eléctrico. En septiembre solicitó una ayuda de emergencia en [CENTRO_1].

## Salud

[PERSONA_1] recibe tratamiento por ansiedad en [CENTRO_3]. [PERSONA_4] padece asma. La abuela materna, Persona 5, colabora en el cuidado de los menores por las tardes.

## Valoración y propuesta

Se aprecia una situación de vulnerabilidad económica sin indicadores de desprotección grave. Se propone tramitar una ayuda para suministros y mantener el seguimiento escolar. Próxima visita: diciembre de 2026."""

# Reordenada y resumida, con añadidos de la IA
RESUMEN_A = """Aquí tienes una versión más breve, empezando por la propuesta:

Propuesta: tramitar una ayuda para suministros y seguir con el colegio la asistencia de [PERSONA_3]. La próxima visita será en diciembre.

Situación económica: [PERSONA_1] cobra un subsidio por desempleo de 480 €/mes y [PERSONA_2] hace trabajos temporales en el campo. Pagan 390 €/mes de alquiler y tienen deudas con la compañía de la luz.

Salud: [PERSONA_1] sigue tratamiento por ansiedad en [CENTRO_3]; [PERSONA_4] tiene asma.

Espero que te sirva. Si quieres, puedo adaptarlo a otro formato."""

# Corta y ambigua: el contenido está en A y en C (misma familia) y la etiqueta, en todos
AMBIGUA_AC = """[PERSONA_1] se muestra colaboradora. Se propone hacer seguimiento con el colegio sobre la asistencia y revisar en diciembre las faltas de asistencia de octubre."""

NADA = """Aquí tienes el texto revisado:

La usuaria acude a la cita acompañada de su hermano. Se valoran las necesidades de vivienda y se le informa de las ayudas de alquiler disponibles. Queda pendiente aportar el certificado de empadronamiento."""

REESCRITA_D = """Propuesta de ayuda de emergencia social

Doña Carmen Ortega Ruiz, residente en Villamar de Arriba, pide una ayuda urgente para pagar el recibo de la electricidad. Convive con su pareja, Karim Benali, y con sus dos hijos.

Dado que los ingresos familiares están por debajo del umbral de la ordenanza, el CEAS Villamar propone una ayuda de 300 € para suministros."""

# Reescritura libre que apenas conserva frases, pero con los seudónimos
CARTA_D = """Estimada Carmen Ortega Ruiz:

Le comunicamos que su solicitud ha sido estudiada. Karim Benali deberá firmar también el anexo. Puede recoger la resolución en el CEAS Villamar.

Atentamente."""


def _por_id(candidatos):
    return {c.informe_id: c for c in candidatos}


def test_reescritura_completa_es_muy_probable_y_destaca_sobre_misma_plantilla():
    cands = puntuar(REESCRITA_A, _historial())
    assert cands[0].informe_id == "A"
    assert cands[0].confianza == "muy_probable"
    otros = _por_id(cands)
    assert "B" not in otros or otros["B"].parecido < cands[0].parecido - 0.3
    assert cands[0].etiquetas_total == len(ETIQ_A)
    # la IA quitó [DNI_2], [TELEFONO_2], [FECHA_NAC_2], [FECHA_NAC_3] y deformó [PERSONA_5]
    assert cands[0].etiquetas_coinciden == 14


def test_resumen_reordenado_sigue_apuntando_al_informe():
    cands = puntuar(RESUMEN_A, _historial())
    assert cands[0].informe_id == "A"
    assert cands[0].confianza in ("muy_probable", "probable")
    assert cands[0].parecido >= 0.5


def test_respuesta_ambigua_entre_dos_informes_de_la_misma_familia_no_es_muy_probable():
    cands = puntuar(AMBIGUA_AC, _historial())
    ids = [c.informe_id for c in cands[:2]]
    assert set(ids) == {"A", "C"}
    assert all(c.confianza != "muy_probable" for c in cands)


def test_respuesta_sin_relacion_no_da_candidatos_fiables():
    cands = puntuar(NADA, _historial())
    assert all(c.confianza == "poco_probable" for c in cands)


def test_seudonimos_identifican_el_informe_aunque_haya_otro_de_la_misma_plantilla():
    cands = puntuar(REESCRITA_D, _historial())
    assert cands[0].informe_id == "D"
    assert cands[0].confianza == "muy_probable"
    assert _por_id(cands).get("E") is None or _por_id(cands)["E"].parecido < 0.5


def test_seudonimos_bastan_aunque_el_texto_cambie_mucho():
    cands = puntuar(CARTA_D, _historial())
    assert cands[0].informe_id == "D"
    assert cands[0].parecido >= 0.8


def test_seudonimos_compartidos_por_usar_las_mismas_no_deciden_solos():
    # Informe F reutiliza los seudónimos de D («usar las mismas»): el texto debe desempatar.
    hist = _historial() + [InformeRef(
        "F", "Seguimiento ayuda emergencia.md", "2026-11-12T10:00:00",
        "Seguimiento de la ayuda\n\nCarmen Ortega Ruiz justifica el gasto de la ayuda con la factura pagada. "
        "Karim Benali ha encontrado trabajo temporal. Se cierra el expediente de emergencia sin incidencias.",
        SEUD_D, "seudonimos")]
    cands = puntuar(REESCRITA_D, hist)
    assert cands[0].informe_id == "D"
    cands = puntuar("Carmen Ortega Ruiz ha justificado el gasto con la factura ya pagada y Karim Benali "
                    "tiene trabajo temporal, así que se cierra el expediente de emergencia.", hist)
    assert cands[0].informe_id == "F"


def test_nombre_de_fichero_es_pista_debil():
    sin = _por_id(puntuar(AMBIGUA_AC, _historial()))
    con = _por_id(puntuar(AMBIGUA_AC, _historial(), nombre_respuesta="Seguimiento caso escolar (IA).docx"))
    assert 0 < con["C"].parecido - sin["C"].parecido <= 0.05


def test_etiquetas_normalizadas():
    assert etiquetas_en("[DIRECCIÓN_1] y [Persona_2] y [TELÉFONO 3]") == {"[DIRECCION_1]", "[PERSONA_2]", "[TELEFONO_3]"}


def test_vacios():
    assert puntuar("", _historial()) == []
    assert puntuar("algo", []) == []
