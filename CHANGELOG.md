# Novedades

Todos los cambios que se notan del Anonimizador. Formato [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y versiones [SemVer](https://semver.org/lang/es/). Cada sección es lo que el programa enseña como «Novedades» de esa versión: frases cortas, para quien lo usa.

## [Sin publicar]

### Añadido
- La primera vez que se abre el programa instalado, un aviso arriba explica que solo se conecta a internet para ver si hay una versión nueva (en GitHub), con un enlace a Ajustes › Actualizaciones para desactivarlo. Se quita con «Entendido».
- Ajustes › Actualizaciones dice a quién se pregunta (GitHub) y qué ve.

## [0.1.4] - 2026-11-27

### Añadido
- Pantalla de Ajustes (el engranaje de arriba), como la Configuración de Windows: actualizaciones con su estado y «Buscar ahora», historial, apariencia, ayuda y «Acerca de».
- Tamaño del texto: Normal, Grande o Muy grande, en todo el programa.
- Desde Ayuda se abren el tutorial, las instrucciones en PDF y la carpeta de ejemplos.
- «Restablecer ajustes», sin tocar el historial.

### Cambiado
- El tema (claro, oscuro o como Windows) pasa de la cabecera a Ajustes › Apariencia.
- El borrado automático y «Borrar todo el historial» pasan a Ajustes › Historial; la versión, a Ajustes › Acerca de.

### Corregido
- Al abrir el programa desde el escritorio ya nunca parece que no pasa nada: si tarda, sale un aviso pequeño abajo a la derecha («El Anonimizador se está abriendo…» o «Actualizando el Anonimizador. Se abrirá solo en cuanto termine.») que se quita solo al abrirse la ventana.
- Si se abre mientras se instala una actualización, ahora sí se abre solo al terminar.
- Si el programa se cerró de golpe (por ejemplo, al apagar el ordenador), la siguiente vez se abre enseguida en vez de quedarse esperando.
- Las actualizaciones ya descargadas se instalan aunque se cierre el programa y se vuelva a abrir enseguida: antes podía seguir abriéndose la versión anterior una y otra vez.

## [0.1.2] - 2026-11-20

### Corregido
- La actualización ya no cierra el programa mientras se está usando: se descarga en segundo plano y se instala al cerrarlo.

### Añadido
- Busca actualizaciones al abrirse y cada pocas horas, y se puede desactivar (ajuste «buscar actualizaciones automáticamente» o directiva de la organización).

## [0.1.1] - 2026-11-20

### Cambiado
- Versión de prueba de la actualización automática: sin cambios visibles.

## [0.1.0] - 2026-11-20

### Añadido
- Instalador de un clic con accesos directos en el escritorio y el menú Inicio.
- Actualizaciones automáticas del programa instalado.
- La versión se ve en pequeño en la pestaña «3. Historial».
