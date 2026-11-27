"""Listas de nombres, apellidos, calles y lugares.

Sirven para dos cosas:
- detectar personas (nombres de pila y apellidos frecuentes en España) e inferir el sexo
  por el nombre de pila;
- inventar seudónimos verosímiles (nombres, apellidos, calles, localidades, centros).

Todo es local; nada se descarga.
"""

from __future__ import annotations

import unicodedata


def plegar(s: str) -> str:
    """Minúsculas y sin tildes, conservando la longitud carácter a carácter."""
    out = []
    for c in s:
        d = unicodedata.normalize("NFD", c)[0]
        low = d.lower()
        out.append(low if len(low) == 1 else d)
    return "".join(out)


# --- Nombres de pila (frecuentes en España, incluidos los más comunes de población extranjera)

NOMBRES_F = """
Adela Adelaida Adriana Agustina Ainara Ainhoa Aitana Alba Alejandra Alicia Alma Almudena Amaia Amalia Amanda Amelia
Amparo Ana Andrea Ángela Ángeles Antonia Anabel Araceli Aránzazu Arantxa Ariadna Aroa Asunción Aurora Azucena Beatriz
Begoña Belén Berta Blanca Candela Carla Carlota Carmen Carmela Carolina Catalina Cayetana Celia Chloe Cintia Clara
Claudia Concepción Consuelo Cristina Daniela Débora Delia Diana Dolores Dulce Elena Eli Elisa Elisabet Elvira Emilia
Emma Encarna Encarnación Esperanza Esther Estefanía Estela Eugenia Eva Fabiola Fátima Felisa Fernanda Filomena Flor
Francisca Gabriela Gema Gemma Genoveva Gisela Gloria Graciela Guadalupe Helena Herminia Hortensia Inés Ingrid
Inmaculada Irene Iris Isabel Itziar Ivana Jana Jennifer Jéssica Jimena Josefa Josefina Juana Judit Julia Juliana
Julieta Laia Lara Laura Leire Leonor Leticia Lidia Lola Lorena Lourdes Lucía Luisa Luna Luz Macarena Magdalena Maite
Manuela Mar Marina Margarita María Mariana Maribel Marisa Marisol Marta Martina Matilde Mercedes Milagros Miriam
Mónica Montserrat Nadia Natalia Nerea Nieves Noa Noelia Nora Nuria Olga Olivia Paloma Paola Patricia Paula Paz Pilar
Purificación Raquel Rebeca Remedios Ramona Regina Reyes Ricarda Rocío Rosa Rosalía Rosario Rut Ruth Sabina Salomé
Samira Sandra Sara Sarah Silvia Sofía Soledad Sonia Susana Tamara Teresa Tatiana Trinidad Valentina Valeria Vanesa
Vanessa Verónica Victoria Violeta Virginia Yaiza Yasmina Yolanda Zaida Zoe Aicha Khadija Naima Nadia Malika Salma
Ioana Ionela Elena Mihaela Andreea Alina Florentina Daniela Yesenia Yuliana Wendy Johana Katherine Lisbeth Maryuri
Dayana Leidy Mariela Milagros Rosmery Encarni Puri Charo Conchi Concha Pepa Pepi Toñi Loli Merche Nati Reme Inma Mari
Marisa Marina Angustias Socorro Visitación Petra Vicenta Teodora Sagrario Begoña Nekane Idoia Irati Uxue Maialen
Iria Uxía Antía Sabela Xiana Noela Carmiña Maruxa Montse Mireia Meritxell Núria Laia Neus Roser Mercè Aina Ainhoa
Fatoumata Aminata Mariama Awa Fanta Oumou Natasha Svetlana Olena Oksana Anastasia Ewa Agnieszka Katarzyna
""".split()

NOMBRES_M = """
Aarón Abel Abdel Abdelkader Abdul Adam Adolfo Adrián Agustín Aitor Alberto Alejandro Alfonso Alfredo Álvaro Amador
Andrés Ángel Aniceto Antonio Armando Arturo Asier Bartolomé Benito Benjamín Bernardo Borja Bruno Carlos César
Cristian Cristóbal Daniel Darío David Diego Domingo Eduardo Elías Emilio Enrique Ernesto Esteban Eugenio Fabián
Federico Felipe Félix Fernando Francisco Gabriel Gerardo Germán Gonzalo Gregorio Guillermo Gustavo Héctor Hugo
Ignacio Iker Isaac Ismael Iván Izan Jaime Javier Jesús Joaquín Jonathan Jordi Jorge José Josué Juan Julián Julio
Leo Leandro Leonardo Lorenzo Lucas Luis Manuel Marc Marcos Mariano Mario Martín Mateo Matías Mauricio Max Miguel
Moisés Nicolás Óscar Pablo Pascual Patricio Pedro Rafael Ramiro Ramón Raúl Ricardo Roberto Rodrigo Rogelio Roque
Rubén Salvador Samuel Santiago Saúl Sebastián Sergio Simón Tomás Ulises Unai Valentín Vicente Víctor Xavier Yeray
Ahmed Ahmad Ali Hassan Hamza Karim Khalid Mohamed Mohammed Mohamed Mustafa Omar Rachid Said Youssef Yusuf Ayoub Bilal
Ilyas Ion Ioan Andrei Mihai Constantin Florin Gheorghe Vasile Bogdan Marius Cristiano Jhon John Kevin Brayan Bryan
Wilson Jhonny Edwin Fredy Wilmer Yeison Anderson Juanjo Juanma Josema Chema Pepe Paco Manolo Toni Nacho Kike Quique
Santi Rafa Fran Dani Edu Alex Jose Jairo Iñaki Iñigo Xabier Koldo Gorka Mikel Ander Ibai Eneko Pau Pol Oriol Jordi
Teodoro Valeriano Venancio Eusebio Fermín Florencio Gaspar Hilario Inocencio Isidoro Isidro Leopoldo Marcelino
Maximiliano Nemesio Primitivo Rufino Severiano Tiburcio Lázaro Benjamín Ezequiel Eloy Erik Ricard
Xosé Xoán Brais Iago Anxo Uxío Breixo Xurxo Roi Antón Pere Joan Josep Arnau Jaume Quim Pep Oriol Albert Ramon
Mamadou Moussa Ibrahima Abdoulaye Ousmane Cheikh Lamine Tomasz Piotr Krzysztof Pawel Oleksandr Dmytro Sergei Ivan
""".split()

# Nombres que también son palabras comunes (o días, flores, virtudes): solo cuentan como
# persona si van con apellido, con tratamiento, en mitad de frase con mayúscula o si el NER lo dice.
NOMBRES_AMBIGUOS = {
    plegar(n)
    for n in """Rosa Pilar Mercedes Dolores Amparo Esperanza Soledad Consuelo Paz Luz Victoria Reyes Nieves
    Rocío Gloria Ángeles Concepción Asunción Encarnación Remedios Purificación Trinidad Socorro Milagros Domingo
    Salvador Leo Marina Flor Dulce Alma Luna Mar Iris Clara Blanca Gema Angustias Visitación Sagrario Amador Pascual
    Bruno Max Martín Jesús Reina Regina Celia Bárbara Inés""".split()
}

NOMBRES_NEUTROS = ["Alex", "Cruz", "Ariel", "Sasha", "Noa", "Eli"]

NOMBRES_F_SET = {plegar(n) for n in NOMBRES_F}
NOMBRES_M_SET = {plegar(n) for n in NOMBRES_M}
NOMBRES_SET = NOMBRES_F_SET | NOMBRES_M_SET


def sexo_de(nombre: str) -> str | None:
    """'F', 'M' o None si el nombre de pila no se conoce o es de los dos."""
    n = plegar(nombre.split()[0]) if nombre.split() else ""
    f, m = n in NOMBRES_F_SET, n in NOMBRES_M_SET
    if f and not m:
        return "F"
    if m and not f:
        return "M"
    if n.endswith("a") and not m:
        return "F" if f else None
    return None


# --- Apellidos frecuentes (para detectar «Sra. Pérez» o «los Ruiz Pérez»)

APELLIDOS = """
García González Rodríguez Fernández López Martínez Sánchez Pérez Gómez Martín Jiménez Ruiz Hernández Díaz Moreno
Muñoz Álvarez Romero Alonso Gutiérrez Navarro Torres Domínguez Vázquez Ramos Gil Ramírez Serrano Blanco Molina
Morales Suárez Ortega Delgado Castro Ortiz Rubio Marín Sanz Núñez Iglesias Medina Garrido Cortés Castillo Santos
Lozano Guerrero Cano Prieto Méndez Cruz Calvo Gallego Vidal León Márquez Herrera Peña Flores Cabrera Campos Vega
Fuentes Carrasco Diez Caballero Reyes Nieto Aguilar Pascual Santana Herrero Lorenzo Montero Hidalgo Giménez Ibáñez
Ferrer Durán Santiago Benítez Mora Vicente Vargas Arias Carmona Crespo Román Pastor Soto Sáez Velasco Moya Soler
Parra Esteban Bravo Gallardo Rojas Pardo Merino Franco Espinosa Izquierdo Lara Rivas Silva Rivera Casado Arroyo
Redondo Camacho Rey Vera Otero Luque Galán Montes Ríos Sierra Segura Carrillo Marcos Marín Soriano Mendoza Robles
Heredia Amador Albarracín Lucena Baños Villalba Castaño Benali Idrissi Navas Vela Salazar Escobar Bermúdez Cuesta
Rosales Valero Mateo Beltrán Quintana Varela Aguirre Bustos Cordero Salas Orozco Paredes Tapia Toledo Sosa Zamora
Ballesteros Barrios Benito Bueno Cabello Calderón Chacón Cid Contreras Correa Cuadrado Duque Escudero Estévez Falcón
Figueroa Gálvez Gámez Guzmán Jurado Lago Lillo Llorente Maldonado Manzano Mateos Miranda Mesa Millán Montoya Mora
Muñiz Ojeda Olmo Palacios Pacheco Peinado Plaza Polo Ponce Quesada Rincón Rueda Ruano Saavedra Sevilla Solís Tello
Trujillo Valle Valencia Villar Zapata Popescu Ionescu Popa Rodrigues Silva Pereira Costa Oliveira Alami Amrani
Bennani Tazi Chakir Haddad Mansouri
""".split()
APELLIDOS_SET = {plegar(a) for a in APELLIDOS}

# --- Para inventar seudónimos

# Apellidos para seudónimos: frecuentes y que no son palabras corrientes (así la restauración
# no confunde «Castillo» con un castillo).
APELLIDOS_SEUDO = """
Aguado Alcalde Armenteros Ballesta Barrientos Becerra Bermejo Cantero Carretero Casares Cebrián Collado Corral
Chaves Escribano Espejo Expósito Gamero Garcés Gimeno Godoy Granados Hurtado Lebrón Leal Maroto Medrano Moreira
Nevado Ordóñez Palomares Pantoja Pineda Portillo Quirós Rebollo Recio Roldán Salcedo Sanabria Sarmiento Tejada
Toribio Trigo Ureña Urrutia Vallejo Velázquez Villegas Yáñez Zurita Carvajal Galindo Guijarro Lorente Montalvo
Ochoa Padilla Quintero Robledo Taboada Valdés Vergara Albendea Barragán Bocanegra Carrascosa Escamilla Galeote
Landete Mollá Quijano Rosado Saldaña Valcárcel
""".split()

CALLES_SEUDO = """
de los Almendros|del Pinar|de la Alameda|de los Tilos|del Romero|de la Fuente Nueva|de las Acacias|del Molino Viejo|
de la Huerta|de los Olivos|del Mirador|de las Eras|de la Esperanza|del Sauce|de los Cerezos|de la Ribera|del Cierzo|
de las Lavanderas|del Albaricoque|de la Retama|de los Arcos|del Brezo|de la Vega Alta|del Tomillo|de las Golondrinas|
del Azafrán|de la Higuera|de los Jazmines|del Espliego|de la Solana""".replace("\n", "").split("|")

LOCALIDADES_SEUDO_A = """Villarejo Navalcruz Torrealba Fuenteclara Valdemora Castrollano Peñalosa Robledillo Casasola
Valdecerezo Hontanar Fresnedo Quintanar Cerralbo Montejaral Almenarejo Robledal Valdelagua Navarredonda Zarzalejo
Fuentelaguna Navaencina Villanieve Torremirón Cañaveral""".split()
LOCALIDADES_SEUDO_B = """de Arriba|del Monte|de la Sierra|de los Llanos|del Río|de Valdeloso|del Campo|de la Vega|
del Encinar|de las Torres""".replace("\n", "").split("|")

CENTROS_SEUDO = """Los Almendros|El Pinar|Los Tilos|La Alameda|Las Acacias|El Mirador|Los Olivos|La Ribera|
Las Eras|El Romeral|Valle Verde|La Solana|Los Arcos|El Brezal|Las Golondrinas""".replace("\n", "").split("|")

DOMINIO_CORREO = "example.com"

# Nombres de pila para seudónimos: españoles corrientes, de una palabra, sin ambigüedad con
# palabras comunes ni con apellidos.
NOMBRES_F_SEUDO = """Adela Adriana Alicia Almudena Ana Andrea Ángela Beatriz Begoña Berta Carla Carlota Carmen Carolina
Celia Claudia Cristina Diana Elena Elisa Elvira Emma Estela Eva Irene Isabel Julia Lara Laura Leonor Lidia Lorena Lucía
Manuela Marta Miriam Mónica Natalia Nerea Noelia Nuria Olga Patricia Paula Raquel Sandra Silvia Sofía Sonia Susana
Teresa Verónica Yolanda""".split()
NOMBRES_M_SEUDO = """Adrián Alberto Alejandro Alfonso Álvaro Andrés Antonio Arturo Borja Carlos César Daniel David
Diego Eduardo Emilio Enrique Ernesto Fernando Francisco Gonzalo Guillermo Héctor Hugo Ignacio Iván Jaime Javier Joaquín
Jorge José Juan Julián Luis Manuel Marcos Mario Miguel Nicolás Óscar Pablo Pedro Rafael Raúl Ricardo Roberto Rodrigo
Rubén Sergio Tomás Víctor""".split()

# --- Hipocorísticos: «Manolo» es «Manuel». Sirve para agrupar «Manuel Ortega» y «Manolo».
HIPOCORISTICOS = {
    plegar(k): {plegar(x) for x in v.split("|")}
    for k, v in {
        "Manolo": "Manuel", "Manoli": "Manuela", "Paco": "Francisco", "Paca": "Francisca", "Curro": "Francisco",
        "Fran": "Francisco", "Pepe": "José", "Pepa": "Josefa", "Pepi": "Josefa", "Lola": "Dolores", "Loli": "Dolores",
        "Concha": "Concepción", "Conchi": "Concepción", "Charo": "Rosario", "Chari": "Rosario", "Nacho": "Ignacio",
        "Quique": "Enrique", "Kike": "Enrique", "Toni": "Antonio", "Toño": "Antonio", "Toñi": "Antonia",
        "Chema": "José", "Merche": "Mercedes", "Puri": "Purificación", "Encarna": "Encarnación",
        "Encarni": "Encarnación", "Pili": "Pilar", "Rafa": "Rafael", "Santi": "Santiago", "Dani": "Daniel|Daniela",
        "Álex": "Alejandro|Alejandra", "Alex": "Alejandro|Alejandra", "Isa": "Isabel", "Nati": "Natividad|Natalia",
        "Inma": "Inmaculada", "Reme": "Remedios", "Mari": "María", "Maite": "María", "Juanjo": "Juan",
        "Juanma": "Juan", "Josema": "José", "Chus": "Jesús|María", "Lupe": "Guadalupe", "Rocío": "Rocío",
        "Sole": "Soledad", "Mila": "Milagros", "Fito": "Adolfo", "Nando": "Fernando", "Lalo": "Eduardo",
        "Edu": "Eduardo", "Javi": "Javier", "Migue": "Miguel", "Rober": "Roberto", "Guille": "Guillermo",
        "Jose": "José", "Bea": "Beatriz", "Cris": "Cristina|Cristian", "Patri": "Patricia", "Vero": "Verónica",
        "Moni": "Mónica", "Susi": "Susana", "Ely": "Elisa|Elena", "Tere": "Teresa", "Marisa": "María",
        "Maribel": "María|Isabel", "Marisol": "María", "Nieves": "María", "Chelo": "Consuelo", "Tina": "Cristina",
        "Montse": "Montserrat", "Carmiña": "Carmen", "Maruxa": "María", "Pepiño": "José", "Xosé": "José",
        "Xoán": "Juan", "Quim": "Joaquim|Joaquín", "Pep": "Josep|José", "Txema": "José", "Iñaki": "Ignacio",
    }.items()
}


def mismo_nombre_de_pila(a: str, b: str) -> bool:
    """¿«a» y «b» pueden ser el mismo nombre de pila? («Manolo» y «Manuel», «José» y «José Luis»)."""
    pa, pb = plegar(a).split(), plegar(b).split()
    if not pa or not pb:
        return False
    if pa == pb:
        return True
    x, y = pa[0], pb[0]
    if len(pa) == 1 and x == y:  # «José» de «José Luis»
        return True
    if len(pa) == 1 and len(pb) >= 1:
        return y in HIPOCORISTICOS.get(x, set()) or x in HIPOCORISTICOS.get(y, set())
    return False


# --- Municipios, provincias y barrios conocidos (los más poblados; no es exhaustiva). Sirve
# para reconocer localidades que el NER no ve y, en notas escritas todo en minúscula, para
# encontrarlas sin mayúscula.
MUNICIPIOS = [m.strip() for m in """
Álava|Albacete|Alicante|Almería|Asturias|Ávila|Badajoz|Baleares|Barcelona|Burgos|Cáceres|Cádiz|Cantabria|Castellón|
Ciudad Real|Córdoba|A Coruña|La Coruña|Cuenca|Girona|Gerona|Granada|Guadalajara|Guipúzcoa|Gipuzkoa|Huelva|Huesca|Jaén|
León|Lleida|Lérida|La Rioja|Logroño|Lugo|Madrid|Málaga|Murcia|Navarra|Pamplona|Ourense|Orense|Oviedo|Palencia|
Las Palmas|Las Palmas de Gran Canaria|Pontevedra|Salamanca|Santa Cruz de Tenerife|Segovia|Sevilla|Soria|Tarragona|
Teruel|Toledo|Valencia|València|Valladolid|Vizcaya|Bizkaia|Bilbao|Zamora|Zaragoza|Ceuta|Melilla|Vitoria|Gasteiz|
Vitoria-Gasteiz|San Sebastián|Donostia|Santander|Palma|Palma de Mallorca|Mallorca|Menorca|Ibiza|Tenerife|Gran Canaria|
Lanzarote|Fuerteventura|Vigo|Gijón|Hospitalet de Llobregat|L'Hospitalet de Llobregat|Elche|Elx|Badalona|Terrassa|
Sabadell|Cartagena|Jerez de la Frontera|Móstoles|Alcalá de Henares|Fuenlabrada|Leganés|Getafe|Alcorcón|Marbella|
Torrejón de Ardoz|Parla|Alcobendas|Reus|Telde|Barakaldo|Lorca|San Cristóbal de La Laguna|La Laguna|Dos Hermanas|
Mataró|Santa Coloma de Gramenet|Torrevieja|Algeciras|Rivas-Vaciamadrid|Rivas Vaciamadrid|Las Rozas|Las Rozas de Madrid|
Pozuelo de Alarcón|San Sebastián de los Reyes|Coslada|Majadahonda|Valdemoro|Collado Villalba|Aranjuez|Arganda del Rey|
Boadilla del Monte|Pinto|Colmenar Viejo|Tres Cantos|San Fernando de Henares|Galapagar|Navalcarnero|Villaviciosa de Odón|
Ciempozuelos|Torrelodones|Mejorada del Campo|Paracuellos de Jarama|Humanes de Madrid|Arroyomolinos|Villanueva de la Cañada|
San Martín de la Vega|Algete|Meco|Moralzarzal|Guadarrama|El Escorial|San Lorenzo de El Escorial|Alpedrete|Griñón|
Villarejo de Salvanés|Chinchón|Velilla de San Antonio|Loeches|Sant Boi de Llobregat|Cornellà de Llobregat|
Sant Cugat del Vallès|Rubí|Viladecans|Castelldefels|El Prat de Llobregat|Granollers|Cerdanyola del Vallès|
Mollet del Vallès|Gavà|Esplugues de Llobregat|Sant Adrià de Besòs|Vilanova i la Geltrú|Manresa|Igualada|Vic|Figueres|
Blanes|Lloret de Mar|Ripollet|Montcada i Reixac|Sant Feliu de Llobregat|Martorell|Molins de Rei|Barberà del Vallès|
Sitges|Vilafranca del Penedès|El Vendrell|Tortosa|Amposta|Valls|Cambrils|Salou|Calafell|Paterna|Torrent|Sagunto|
Sagunt|Gandía|Gandia|Mislata|Burjassot|Alzira|Sueca|Ontinyent|Xàtiva|Manises|Quart de Poblet|Aldaia|Alaquàs|Alaquas|
Picassent|Catarroja|Silla|Xirivella|Paiporta|Alfafar|Benetússer|Massamagrell|Puçol|Llíria|Cullera|Oliva|Requena|Utiel|
Elda|Petrer|Alcoy|Alcoi|Orihuela|Benidorm|Villena|San Vicente del Raspeig|Sant Vicent del Raspeig|Denia|Dénia|Jávea|
Xàbia|Calpe|Altea|Villajoyosa|Santa Pola|Crevillent|Novelda|Aspe|Ibi|Castellón de la Plana|Castelló de la Plana|
Vila-real|Villarreal|Burriana|Vinaròs|Benicarló|Onda|Almassora|Molina de Segura|Alcantarilla|Cieza|Yecla|Jumilla|
Águilas|Mazarrón|Torre-Pacheco|San Javier|Totana|Caravaca de la Cruz|Archena|Utrera|Alcalá de Guadaíra|
Mairena del Aljarafe|Écija|La Rinconada|Los Palacios y Villafranca|Coria del Río|Carmona|Lebrija|Morón de la Frontera|
Camas|Tomares|San Juan de Aznalfarache|Bormujos|Montequinto|Osuna|Marchena|Estepa|Lora del Río|Brenes|Gines|Espartinas|
Torremolinos|Benalmádena|Fuengirola|Mijas|Vélez-Málaga|Estepona|Antequera|Rincón de la Victoria|Alhaurín de la Torre|
Alhaurín el Grande|Coín|Nerja|Ronda|Cártama|Manilva|Lucena|Puente Genil|Montilla|Priego de Córdoba|Cabra|Palma del Río|
Baena|Pozoblanco|Motril|Almuñécar|Armilla|Maracena|Baza|Guadix|Loja|Las Gabias|La Zubia|Huétor Vega|Ogíjares|Santa Fe|
Atarfe|Linares|Andújar|Úbeda|Baeza|Martos|Alcalá la Real|La Carolina|Bailén|Roquetas de Mar|El Ejido|Níjar|Vícar|Adra|
Huércal-Overa|Vera|Jerez|San Fernando|Chiclana de la Frontera|El Puerto de Santa María|Sanlúcar de Barrameda|
La Línea de la Concepción|Puerto Real|Arcos de la Frontera|Rota|Barbate|Conil de la Frontera|Los Barrios|San Roque|
Tarifa|Ubrique|Lepe|Almonte|Moguer|Isla Cristina|Ayamonte|Punta Umbría|Cartaya|Mérida|Don Benito|Almendralejo|
Villanueva de la Serena|Zafra|Montijo|Olivenza|Plasencia|Navalmoral de la Mata|Coria|Trujillo|Talavera de la Reina|
Illescas|Seseña|Torrijos|Sonseca|Mora|Consuegra|Madridejos|Quintanar de la Orden|Ocaña|Yuncos|Burguillos de Toledo|
Puertollano|Tomelloso|Alcázar de San Juan|Valdepeñas|Manzanares|Daimiel|La Solana|Miguelturra|Hellín|Villarrobledo|
Almansa|La Roda|Tarancón|Azuqueca de Henares|Alovera|Cabanillas del Campo|Sigüenza|Laguna de Duero|Medina del Campo|
Arroyo de la Encomienda|Miranda de Ebro|Aranda de Duero|Ponferrada|San Andrés del Rabanedo|Astorga|Santa Marta de Tormes|
Béjar|Ciudad Rodrigo|Benavente|Torrelavega|Castro Urdiales|Camargo|Piélagos|Laredo|Avilés|Siero|Langreo|Mieres|
Castrillón|Llanera|Corvera|Santiago de Compostela|Ferrol|Narón|Oleiros|Arteixo|Carballo|Culleredo|Vilagarcía de Arousa|
Redondela|Cangas|Marín|Ponteareas|Lalín|Monforte de Lemos|Getxo|Portugalete|Santurtzi|Basauri|Leioa|Sestao|Galdakao|
Durango|Erandio|Llodio|Irún|Errenteria|Eibar|Zarautz|Arrasate|Hernani|Tolosa|Tudela|Barañáin|Burlada|Estella|
Calahorra|Arnedo|Haro|Calatayud|Utebo|Ejea de los Caballeros|Monzón|Barbastro|Jaca|Alcañiz|Balaguer|Tàrrega|Salt|Olot|
Palamós|Calvià|Manacor|Llucmajor|Marratxí|Inca|Ciutadella|Maó|Mahón|Santa Eulària des Riu|Sant Antoni de Portmany|
Arona|Adeje|Granadilla de Abona|La Orotava|Los Realejos|Puerto de la Cruz|Santa Lucía de Tirajana|Arucas|Ingenio|
Agüimes|Arrecife|Puerto del Rosario|Mogán|San Bartolomé de Tirajana|Vallecas|Puente de Vallecas|Villa de Vallecas|
Carabanchel|Usera|Latina|Moratalaz|Vicálvaro|San Blas|Hortaleza|Tetuán|Chamberí|Chamartín|Lavapiés|Malasaña|Arganzuela|
Ciudad Lineal|Fuencarral|Barajas|Villaverde|Orcasitas|Entrevías|Pan Bendito|Cañada Real|Nou Barris|Sant Andreu|
Sant Martí|Horta-Guinardó|Gràcia|Sants|Les Corts|Sarrià|El Raval|La Mina|Bellvitge|Triana|Macarena|Los Remedios|
Bellavista|Polígono Sur|Las Tres Mil Viviendas|Torreblanca|Cerro-Amate|Bermejales|Delicias|Actur|Torrero|Las Fuentes|
Valdefierro|El Bercial
""".replace("\n", "").split("|") if m.strip()]
MUNICIPIOS_SET = {plegar(m) for m in MUNICIPIOS}

# En notas escritas todo en minúscula solo se buscan los municipios que no son palabras
# corrientes («dos hermanas», «palma», «pinto», «real», «mora»… no).
MUNICIPIOS_RIESGO_MINUS = {
    plegar(m) for m in """Dos Hermanas|Palma|Pinto|Parla|Ronda|Granada|León|Vera|Mora|Coria|Cabra|Silla|Oliva|Estepa|
Salt|Inca|Onda|Ibi|Aspe|Rota|Cangas|Marín|Haro|Jaca|Vic|Olot|Gines|Camas|Brenes|Baza|Loja|Adra|Coín|Santa Fe|Martos|
Ingenio|Retiro|Latina|Sants|Gràcia|Delicias|Actur|Torrero|Las Fuentes|Triana|Macarena|Los Remedios|Bellavista|Barajas|
Tolosa|Durango|Llanera|Corvera|Laredo|Camargo|La Mina|San Blas|Valls|Blanes|Alcoy|Mijas|Lepe|Rubí|Medina del Campo|
Puerto Real|La Solana|Manzanares|San Fernando|San Roque|San Javier|Mallorca|Menorca|Ibiza""".replace("\n", "").split("|")
}
