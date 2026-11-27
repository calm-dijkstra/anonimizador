"""Punto de entrada del ejecutable (empaquetar.spec)."""

import multiprocessing

if __name__ == "__main__":
    multiprocessing.freeze_support()
    # Lo primero: si Velopack lo llama al instalar, actualizar o desinstalar, atiende el aviso y
    # termina aquí. Sin instalar con Setup.exe no hace nada (ni carga velopack).
    from anonimizador.actualizaciones import arrancar_velopack

    arrancar_velopack()
    from anonimizador.lanzador import main

    main()
