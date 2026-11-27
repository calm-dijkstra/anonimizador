"""Arranque: detección del doble clic dentro del zip y flags de Edge."""

from pathlib import Path
from pathlib import PureWindowsPath as P

import pytest

from anonimizador.lanzador import FLAGS_EDGE, HOSTS_PREVIEW, PREFERENCIAS, abierto_desde_el_zip, argumentos, main

TEMP = r"C:\Users\ana\AppData\Local\Temp"


def test_dentro_del_zip_por_la_ruta():
    exe = P(r"C:\Users\ana\Downloads\Anonimizador.zip\Anonimizador\Anonimizador.exe")
    assert abierto_desde_el_zip(exe, None)


def test_dentro_de_la_carpeta_temporal(tmp_path):
    exe = tmp_path / "Temp1_Anonimizador.zip" / "Anonimizador" / "Anonimizador.exe"
    assert abierto_desde_el_zip(exe, str(tmp_path))
    otra = tmp_path / "Rad3F2A1" / "Anonimizador.exe"
    assert abierto_desde_el_zip(otra, str(tmp_path))


def test_descomprimido_no_avisa(tmp_path):
    exe = tmp_path / "Descargas" / "Anonimizador" / "Anonimizador.exe"
    assert not abierto_desde_el_zip(exe, str(tmp_path / "Temp"))
    assert not abierto_desde_el_zip(Path(r"C:\Anonimizador\Anonimizador.exe"), TEMP)


def test_smartscreen_por_preferencia_y_no_por_flag():
    # Por flag, Edge muestra una barra amarilla de «seguridad en peligro».
    assert not any("SmartScreen" in f for f in FLAGS_EDGE)
    assert PREFERENCIAS["smartscreen"] == {"enabled": False}


# ---------------------------------------------------------------- cuándo se da la ventana por cerrada
# Reloj falso: `dormir` avanza el tiempo, así las pruebas no esperan de verdad.

from anonimizador.lanzador import esperar_cierre_edge  # noqa: E402


class _ProcesoQueYaSalio:
    def wait(self):
        return 0


class _Reloj:
    def __init__(self):
        self.t = 1000.0
        self.ultimo = self.t   # última petición: al arrancar el servidor

    def __call__(self):
        return self.t

    def dormir(self, s):
        self.t += s


def _esperar(reloj, en_uso, tope=3600, silencio=60, latidos=None):
    """Llama a esperar_cierre_edge y devuelve los segundos que ha tardado en volver (o None si no vuelve antes de `tope`)."""
    inicio = reloj.t

    def dormir(s):
        reloj.dormir(s)
        if latidos:
            latidos(reloj)
        if reloj.t - inicio > tope:
            raise TimeoutError

    try:
        esperar_cierre_edge(_ProcesoQueYaSalio(), Path("perfil"), lambda: reloj.ultimo, silencio=silencio,
                            paso=1.0, en_uso=lambda p: en_uso(reloj.t - inicio), reloj=reloj, dormir=dormir)
    except TimeoutError:
        return None
    return reloj.t - inicio


def test_primera_vez_el_lockfile_aparece_tarde_y_sigue_abierto():
    # El proceso lanzado sale al momento; Edge bloquea el perfil a los 5 s y la ventana sigue abierta 10 min.
    reloj = _Reloj()
    tardo = _esperar(reloj, lambda t: 5 <= t < 600)
    assert tardo is not None and tardo >= 600   # no se apaga mientras el perfil está en uso


def test_sin_lockfile_pero_con_latidos_sigue_abierto():
    reloj = _Reloj()

    def latir(r):
        if (r.t - 1000) % 15 == 0:
            r.ultimo = r.t

    assert _esperar(reloj, lambda t: False, tope=1800, latidos=latir) is None   # media hora y sigue


def test_sin_ventana_ni_peticiones_se_apaga_tras_el_silencio():
    reloj = _Reloj()
    tardo = _esperar(reloj, lambda t: False, silencio=60)
    assert tardo is not None and 60 <= tardo <= 61


def test_al_cerrar_la_ventana_espera_el_silencio_desde_la_ultima_peticion():
    # Ventana abierta 5 min con latidos; se cierra: se apaga 60 s después de la última señal.
    reloj = _Reloj()

    def latir(r):
        if r.t - 1000 < 300 and (r.t - 1000) % 15 == 0:
            r.ultimo = r.t

    tardo = _esperar(reloj, lambda t: t < 300, silencio=60, latidos=latir)
    assert tardo is not None and 300 + 60 - 15 <= tardo <= 300 + 61


def test_la_pagina_da_senales_de_vida_y_avisa_si_se_cierra():
    web = Path(__file__).resolve().parents[1] / "src" / "anonimizador" / "web"
    js = (web / "app.js").read_text(encoding="utf-8")
    assert "setTimeout(latido" in js and "'/api/estado'" in js
    assert 'id="cerrado"' in (web / "index.html").read_text(encoding="utf-8")


# ---------------------------------------------------------------- perfil nuevo sin sondeo de contraseña

def test_hora_chrome_microsegundos_desde_1601():
    from datetime import datetime, timezone

    from anonimizador.lanzador import hora_chrome

    assert hora_chrome(datetime(1601, 1, 1, tzinfo=timezone.utc)) == "0"
    # 1970-01-01 = 11644473600 s después de 1601-01-01 (época de FILETIME de Windows)
    assert hora_chrome(datetime(1970, 1, 1, tzinfo=timezone.utc)) == str(11644473600 * 10**6)
    # Mismo formato que escribe Edge (valor real de un Local State de 2026)
    real = "13432638766664808"
    assert len(hora_chrome()) == len(real) and hora_chrome().isdigit()


def test_perfil_nuevo_lleva_la_fecha_de_contrasena_y_no_pisa_la_de_edge(tmp_path):
    import json

    from anonimizador.lanzador import preparar_perfil

    preparar_perfil(tmp_path)
    estado = json.loads((tmp_path / "Local State").read_text(encoding="utf-8"))
    marca = estado["password_manager"]["os_password_last_changed"]
    assert isinstance(marca, str) and marca.isdigit() and int(marca) > 13_400_000_000_000_000
    assert estado["user_experience_metrics"] == {"reporting_enabled": False}

    estado["password_manager"]["os_password_last_changed"] = "13432638766664808"
    estado["password_manager"]["os_password_blank"] = False
    (tmp_path / "Local State").write_text(json.dumps(estado), encoding="utf-8")
    preparar_perfil(tmp_path)
    otra = json.loads((tmp_path / "Local State").read_text(encoding="utf-8"))
    assert otra["password_manager"] == {"os_password_last_changed": "13432638766664808", "os_password_blank": False}


def test_host_extra_solo_en_preview():
    assert argumentos(["--preview", "--host", "proxy.lan", "--host", ".lan"]).host == ["proxy.lan", ".lan"]
    assert argumentos([]).host == []
    assert ".ts.net" in HOSTS_PREVIEW
    with pytest.raises(SystemExit, match="preview"):
        main(["--host", "proxy.lan"])
