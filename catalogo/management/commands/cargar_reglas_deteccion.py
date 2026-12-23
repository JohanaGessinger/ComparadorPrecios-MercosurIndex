"""
Carga las reglas de detección automática para el nuevo flujo de scraping por
descubrimiento: palabras excluidas y tipos conocidos (con sus sinónimos) por
componente, más un término de búsqueda en español por defecto (el propio
nombre del componente) para cada uno.

Uso: python manage.py cargar_reglas_deteccion
Idempotente: se puede correr varias veces sin duplicar datos.
"""

import itertools

from django.core.management.base import BaseCommand

from catalogo.models import (
    AliasMarca, ComponenteCanasta, Marca, PalabraExcluida, SinonimoTipo, TerminoBusqueda, TipoConocido,
)

PALABRAS_EXCLUSION = {
    "Aceite": [
        "esencial", "corporal", "capilar", "cabello", "cosmético", "cosmetico",
        "bebé", "bebe", "bronceador", "lubricante", "motor", "hidráulico", "hidraulico",
        "atun", "atún", "jabon", "jabón", "glade", "aromatizante", "repuesto",
        "cabelo", "pentear",
        "sardina", "caballa",
    ],
    "Arroz": [
        "galleta", "galletita", "leche", "harina", "fideo", "premezcla", "snack", "alfajor", "cereal",
        "tostada", "tost", "tempero", "farinha", "macarrão", "macarrao", "leite",
    ],
    "Azúcar": [
        "algodón", "algodon", "exfoliante", "depilación", "depilacion", "cosmético", "cosmetico",
        "s/azucares", "s/azucar", "sin azucar", "sin azúcar", "zero azucar", "zero azúcar",
        "s.azucar",
    ],
    "Café": [
        "cafetera", "taza", "vaso", "aromatizante", "perfume", "jabón", "jabon",
        "coador", "suporte",
    ],
    "Caldo": ["calzado", "mascota", "perro", "gato"],
    "Fideos": ["piscina", "flotador", "pileta"],
    "Galletitas": ["mascota", "perro", "gato"],
    "Harina": [
        "leudante", "premezcla", "maíz", "maiz", "arroz", "mandioca", "fécula", "fecula", "milho",
        "láctea", "lactea",
    ],
    "Harina de maíz": ["trigo", "arroz", "mandioca", "premezcla"],
    "Fécula de mandioca": ["maíz", "maiz"],
    "Mayonesa": [
        "salsa golf", "salsa", "aderezo", "shampoo", "champú", "champu", "mascarilla",
    ],
    "Sal": [
        "galleta", "galletita", "tostada", "salame", "salchicha", "salmon", "salmón",
        "mani", "maní", "tost",
    ],
    "Vinagre": ["vinagreta", "aderezo", "limpiador", "limpieza"],
    "Yerba": ["yerbera", "bombilla", "termo", "yerbero", "saq", "saquito", "saquitos"],
    "Lenteja": ["lentejuela", "cosmético", "cosmetico", "maquillaje"],
    "Arveja": ["proteína", "proteina", "snack"],
    "Poroto": ["semilla", "semillas", "siembra"],
    "Acelga": ["semilla", "semillas", "plantín", "plantin"],
    "Lechuga": ["semilla", "semillas", "plantín", "plantin"],
    "Tomate": [
        "juguete", "semilla", "semillas", "ketchup", "shampoo", "champú", "champu",
        "cubeteado", "cubeteados", "triturado", "triturados", "enlatado", "enlatados",
        "lata", "envasado", "conserva", "puré", "pure",
    ],
    "Zanahoria": ["semilla", "semillas", "jugo", "extracto"],
    "Zapallo": ["semilla", "semillas", "decorativo", "decoración", "decoracion"],
    "Cebolla": ["semilla", "semillas", "cebollín", "cebollin"],
    "Ajo": ["semilla", "semillas", "shampoo", "champú", "champu"],
    "Choclo": ["semilla", "semillas", "harina", "polenta", "snack"],
    "Repollo": ["semilla", "semillas", "plantín", "plantin"],
    "Morrón": ["semilla", "semillas", "plantín", "plantin"],
    "Papas": [
        "papel", "papilla", "puré", "pure", "fritas", "frita", "chips", "snack",
        "instantáneo", "instantaneo", "instantánea", "instantanea", "instantaneas", "instantáneas",
    ],
    "Mandioca": ["harina", "fécula", "fecula", "almidón", "almidon", "semilla", "semillas"],
    "Manzana": [
        "shampoo", "champú", "champu", "jabón", "jabon", "perfume", "aromatizante", "semilla", "semillas",
    ],
    "Mandarina": ["shampoo", "champú", "champu", "perfume", "aromatizante", "semilla", "semillas"],
    "Naranja": [
        "shampoo", "champú", "champu", "perfume", "aromatizante", "limpiador", "semilla", "semillas",
    ],
    "Banana": ["shampoo", "champú", "champu", "perfume", "aromatizante", "semilla", "semillas"],
    "Pera": ["shampoo", "champú", "champu", "perfume", "aromatizante", "semilla", "semillas"],
    "Sandía": [
        "semilla", "semillas", "shampoo", "champú", "champu", "perfume", "aromatizante",
    ],
    "Palta": ["shampoo", "champú", "champu", "mascarilla", "crema", "semilla", "semillas"],
    "Durazno": ["shampoo", "champú", "champu", "perfume", "aromatizante", "semilla", "semillas"],
    "Asado": [
        "asadera", "asador", "parrilla", "carbón", "carbon", "utensilio",
        "espeto", "cubiertos", "tenedor", "plato", "celofán", "celofan", "manta", "folha",
    ],
    "Espinazo": ["juguete"],
    "Paleta": ["pintura", "pintar", "maquillaje", "cosmética", "cosmetica", "pincel"],
    "Carne Picada": [
        "soja", "proteína vegetal", "proteina vegetal", "hamburguesa vegetal",
        "hamburguesa vegana", "medallón vegetal", "medallon vegetal",
    ],
    "Carne de Cerdo": ["mascota", "perro", "gato", "alimento animal"],
    "Pollo": [
        "caldo", "sabor", "mascota", "perro", "gato", "alimento animal", "pastel", "pedigree",
        "ravioles", "sorrentino", "sorrentinos", "patita",
    ],
    "Pescado": ["mascota", "perro", "gato", "alimento animal", "anzuelo", "pesca"],
    "Jamón": [
        "sabor", "caldo", "galleta", "galletita", "snack", "pastel", "empanada",
        "ravioles", "sorrentino", "sorrentinos", "capelettini", "cappelletis", "cappelletti", "tostada", "saladix", "mbeju"],
    "Salame": ["sabor", "galleta", "galletita", "snack"],
    "Chorizo": ["juguete", "dulce", "bife chorizo", "bife de chorizo"],
    "Mortadela": ["sabor", "galleta", "galletita", "snack"],
    "Leche": [
        "shampoo", "champú", "champu", "crema corporal", "crema facial",
        "jabón", "jabon", "acondicionador", "cosmético", "cosmetico", "magdalenas", "magdalena",
        "dulce de leche", "dulce leche", "pan de leche", "desodorante", "roll on", "roll-on",
        "chocolate",
        "d d leche", "d.d.leche", "postre",
        "chocolatada", "condensada",
    ],
    "Manteca": ["cacao", "corporal", "karité", "karite", "cosmético", "cosmetico", "papel manteca", "papel"],
    "Queso": [
        "corporal", "facial", "cosmético", "cosmetico", "cereal", "chocolate", "jabón", "jabon",
        "rallador", "utensilio", "snack", "salgadinho", "azeitona", "biscoito", "bolacha", "pão",
        "lasanha", "sorrentino", "fettuccine", "molho", "pizza", "capeletti", "ravioli", "pastel",
        "fondue", "batata", "tekitos", "chicken", "empanado", "nuggets", "mistura", "pacottini",
        "recheado", "recheio", "empanada", "torneadito",
    ],
    "Yogur": ["mascota", "perro", "gato", "yogurtera"],
    "Dulce de leche": [
        "sabor", "aroma", "esencia", "helado", "galleta", "galletita", "pan dulce", "postre",
        "yogur", "yogurt",
    ],
    "Pan": [
        "rallado", "dulce", "panettone", "panetone", "hamburguesa", "pancho",
        "shampoo", "champú", "champu", "acondicionador", "acond", "cosmético", "cosmetico",
        "empanada", "empanadas", "pan de carne", "queso"],
    "Mermelada": ["aromatizante", "esencia"],
    "Miel": [
        "cosmético", "cosmetico", "shampoo", "champú", "champu", "jabón", "jabon",
        "saq", "saquito", "saquitos", "taragui", "acondicionador",
        "galletita", "galletitas", "menthoplus", "abacaxi", "caramelo"],
    "Dulce de batata": ["sabor a", "aroma", "esencia", "helado"],
    "Tomate envasado": [
        "shampoo", "champú", "champu", "jabón", "jabon", "crema", "semilla", "semillas",
    ],
    "Huevos": ["pascua", "chocolate", "juguete", "semilla", "semillas"],
    "Gaseosa": ["máquina", "maquina", "juguete", "mascota", "perro", "gato"],
    "Jugo Concentrado": ["polvo", "listo", "preparado", "shampoo", "champú", "champu"],
    "Cerveza": ["shampoo", "champú", "champu", "jabón", "jabon"],
    "Vino": ["vinagre", "vinagreta", "salsa", "perfume", "aroma", "esencia", "espumante", "champagne", "champaña"],
    "Caña": ["pescar", "pesca", "bambú", "bambu", "planta", "semilla", "semillas"],
}

# Exclusiones que salieron de auditar lo que Stock (Paraguay) aprobó solo en su primera
# corrida: alimento para mascotas, sopas/condimentos, snacks y bazar que compartían
# la palabra del componente. Como toda regla, rige para todos los comercios.
PALABRAS_EXCLUSION_STOCK = {
    "Aceite": ["acondicionador", "shampoo", "crema de peinar", "mayonesa", "aderezo"],
    "Arroz": ["perros", "dog", "sopa", "salsa", "condimento"],
    "Asado": ["alimento", "perros", "gatos", "gatitos", "cachorros", "snack", "aderezo", "tostaditas", "sabor"],
    "Azúcar": ["cero azucar", "0% azucar", "c/azucar", "con azucar", "chicle", "mate cocido"],
    "Café": ["cappuccino", "leche con"],
    "Carne de Cerdo": ["condimento"],
    "Caña": ["miel"],
    "Dulce de leche": ["alfajor", "alfajores"],
    "Harina": ["tortilla", "tortillas"],
    "Huevos": ["milka", "codorniz", "fideo", "fideos", "bombon", "cofler", "conserva"],
    "Jamón": ["rebozada", "sadinesa", "papas fritas", "raviolitos", "tortelletis", "untable", "merienda"],
    "Leche": ["yogur", "yogurt", "galleta", "galletita", "alfajor", "cachorros", "dog", "gatitos", "mani", "madalenas", "dulce d/leche", "d/leche"],
    "Manteca": ["palomitas", "coquiton", "coquitin", "coquitos", "palitin", "rosquita", "medialunas", "mani", "a la manteca"],
    "Mayonesa": ["ensalada", "ketchup"],
    "Mermelada": ["galleta", "galletas", "pepas"],
    "Miel": ["cocido", "te supremo", "aderezo", "mostaza"],
    "Paleta": ["fiambre"],
    "Pan": ["mezcla", "premezcla", "pre-mezcla", "jabon", "manteca"],
    "Pescado": ["sabor", "condimento", "gatitos", "cat chow"],
    "Pollo": ["dog", "alimen", "fideo", "fideos", "rebozada", "rellena", "tarta", "condimento", "sab"],
    "Queso": ["papas", "sopa", "rebozada", "sadinesa", "mani", "chorizo", "merienda", "pan"],
    "Sal": ["manteca", "palomitas", "tostitos", "acondicionador", "palito", "condimento", "sin sal", "s/ sal", "s/sal", "c/sal", "con sal"],
    "Vino": ["copa", "espumoso"],
    "Vinagre": ["condimento", "cebollitas"],
    "Yogur": ["cerealbar"],
}
PALABRAS_EXCLUSION_STOCK["Leche"] += [
    "arroz con leche", "pure", "milka", "galle", "3 leches", "cocido", "cappuccino", "cereal", "cafe con leche",
]
PALABRAS_EXCLUSION_STOCK["Queso"] += ["doritos", "pantodos", "lasagna", "chancho", "calabresa c/queso", "calabresa con queso", "pancho"]
PALABRAS_EXCLUSION_STOCK["Fideos"] = ["sopa"]
# Tanda posterior: lo que el usuario pidió excluir al revisar los pendientes de Stock (accesorios, cosmética,
# cereales de desayuno, pasta al huevo, "esqueleto" = cajón de cerveza/gaseosa, etc.).
PALABRAS_EXCLUSION_STOCK["Aceite"] += ["cuticulas", "anchoas", "estuche", "kits", "carey"]
PALABRAS_EXCLUSION_STOCK["Aceite"] += ["hummus"]
PALABRAS_EXCLUSION_STOCK["Arroz"] += ["cerea", "krispis"]
PALABRAS_EXCLUSION_STOCK["Asado"] += ["bolsa", "juego", "palitos", "recetario"]
PALABRAS_EXCLUSION_STOCK["Azúcar"] += ["impalpable", "mani"]
PALABRAS_EXCLUSION_STOCK["Café"] = ["filtro", "pote para", "batidor"]
PALABRAS_EXCLUSION_STOCK["Caña"] = ["azucar"]
PALABRAS_EXCLUSION_STOCK["Carne de Cerdo"] += ["salsa"]
PALABRAS_EXCLUSION_STOCK["Cerveza"] = ["esqueleto", "tergopor", "telgopor", "manija"]
PALABRAS_EXCLUSION_STOCK["Fideos"] += ["cuchara"]
PALABRAS_EXCLUSION_STOCK["Galletitas"] = ["arroz"]
PALABRAS_EXCLUSION_STOCK["Gaseosa"] = ["esqueleto"]
PALABRAS_EXCLUSION_STOCK["Huevos"] += ["fetuccini", "sorpresa", "peppa"]

# Exclusiones que salieron de auditar lo que aprobó solo un supermercado brasileño de nombres abreviados en su primera
# corrida. Sus nombres vienen abreviados ("Bisc" = biscoito, "Sh" = shampoo, "Cr trat" =
# creme de tratamento, "Ovo choc" = huevo de pascua): cosmética capilar con óleo, galletitas
# y sopas instantáneas con el sabor de otro producto, huevos de chocolate, etc.
PALABRAS_EXCLUSION_BRASIL = {
    "Aceite": ["creme", "sh", "cr", "cond", "trat", "elseve", "fructis", "sabao", "capsula", "hidrat", "novex"],
    "Arroz": ["flocos", "bisc", "torrone", "mucilon", "alimento", "sopinha"],
    "Arveja": ["hamburguer"],
    "Asado": ["sopa", "lamen"],
    "Azúcar": ["canela", "cocada", "z/acucar", "ovo"],
    "Café": ["aguardente", "bisc", "alimento", "caneca"],
    "Caldo": ["sopa"],
    "Cerveza": ["linguica"],
    "Dulce de leche": ["bisc", "panettone", "choc", "ovo"],
    "Fideos": ["sopao"],
    "Fécula de mandioca": ["antisseptico", "rosca", "roscao"],
    "Harina de maíz": ["mist", "bolo"],
    "Huevos": ["choc", "kinder", "pascoa"],
    "Jamón": ["bisc", "yokitos", "pipoca"],
    "Leche": ["bisc", "wafer", "pedigree", "biscrok"],
    "Lenteja": ["sopinha"],
    "Manteca": ["bisc", "nissin", "lamen"],
    "Miel": ["bisc", "ketchup"],
    "Pan": ["pao de mel", "bisc", "mist", "melhorador", "pasta"],
    "Pollo": ["nissin", "lamen", "escondidinho"],
    "Poroto": ["nissin", "sopa", "sopao"],
    "Queso": ["bisc", "yokitos", "pipoca", "chips", "cheetos", "fandangos"],
    "Sal": ["sopa", "bisc", "tonico", "iogurte", "snack"],
    "Vinagre": ["shampoo", "sh", "creme", "cond"],
    "Vino": ["sagu"],
    "Yogur": ["bala", "hidrat", "monange"],
}
PALABRAS_EXCLUSION_BRASIL["Aceite"] += ["spray"]
# Tanda posterior, de auditar Ítalo (Brasil): panadería por kilo (sonhos, tortas, rocamboles), repelentes/limpiadores con "óleo".
PALABRAS_EXCLUSION_BRASIL["Aceite"] += ["repelente", "limpador", "citronela", "essenciais"]
PALABRAS_EXCLUSION_BRASIL["Arroz"] += ["lamen"]
PALABRAS_EXCLUSION_BRASIL["Asado"] += ["sopao", "flay"]
PALABRAS_EXCLUSION_BRASIL["Azúcar"] += ["pacoquinha", "donuts"]
PALABRAS_EXCLUSION_BRASIL["Dulce de leche"] += ["sonho", "rocambole", "cuca", "cha"]
PALABRAS_EXCLUSION_BRASIL["Harina"] = ["gelatina"]
PALABRAS_EXCLUSION_BRASIL["Harina de maíz"] += ["broa"]
PALABRAS_EXCLUSION_BRASIL["Leche"] += ["fondant", "torta", "rocambole", "cafe com leite"]
PALABRAS_EXCLUSION_BRASIL["Manteca"] += ["abacate"]
PALABRAS_EXCLUSION_BRASIL["Mermelada"] = ["biscoito", "trufa"]
PALABRAS_EXCLUSION_BRASIL["Pan"] += ["pao de lo"]
PALABRAS_EXCLUSION_BRASIL["Pescado"] = ["dog", "empanado"]
PALABRAS_EXCLUSION_BRASIL["Queso"] += ["sanduiche"]
PALABRAS_EXCLUSION_BRASIL["Vinagre"] += ["pepino"]
PALABRAS_EXCLUSION_BRASIL["Yogur"] += ["requeijao", "drops", "mentos"]

# Tanda posterior, de una lista de pendientes brasileña: cosmética, bazar y comida de mascotas que se colaron
# por una palabra del componente ("óleo" en un desodorante, "café" en un esmalte, "vinho" en un rack).
for _componente, _palabras in {
    "Aceite": ["desod", "esmalte", "reparador", "farmax", "leite de aveia"],
    "Arroz": ["colher", "kit", "lava", "meia"],
    "Asado": ["flor", "farofa", "pizza", "sal temp", "sal de"],
    "Azúcar": ["erva", "colorido", "de cor", "pote", "saco"],
    "Café": ["soberana", "pietrobon", "florestal", "toffees", "licor", "esmalte", "guardanapo", "conj", "pastilha", "tint"],
    "Cerveza": ["caneca", "porta"],
    "Chorizo": ["funil"],
    "Dulce de leche": ["bala", "wafer"],
    "Fécula de mandioca": ["bisc"],
    "Galletitas": ["dog"],
    "Leche": ["bifinho", "baby", "mamadeira", "confeti", "fervedor", "ovinhos", "porta"],
    "Manteca": ["cacau", "ampola", "lip", "salgadinho"],
    "Miel": ["bolachao", "coquetel", "freegells", "rapadura", "algodao"],
    "Pan": ["faca", "forma de pao", "forma pao", "prato"],
    "Pescado": ["friskies", "sal temperado"],
    "Pollo": ["bifinho", "threecats", "friskies", "palitinho", "primocao", "raviolli", "sal temperado", "coquetel"],
    "Poroto": ["conj", "conjunto", "socador", "broto"],
    "Queso": ["livro", "plaina", "petiscos", "pasteis", "calzone", "palito salgado"],
    "Sal": ["odorizador", "odorizante", "pasta"],
    "Salame": ["bisc"],
    "Vino": ["esmalte", "corante", "rack", "sacola", "suporte", "cooler", "chopp"],
    "Yerba": ["detergente"],
    "Yogur": ["goma"],
}.items():
    PALABRAS_EXCLUSION_BRASIL.setdefault(_componente, []).extend(_palabras)

PALABRAS_EXCLUSION_BRASIL["Huevos"] += ["frigideira", "forma", "batedor", "omeleteira", "porta", "caixa", "pick", "baby", "codorna"]
PALABRAS_EXCLUSION_BRASIL["Arroz"] += ["cao", "nutrilon", "papel"]
PALABRAS_EXCLUSION_BRASIL["Huevos"] += ["ferrero", "goma", "dip", "loko"]
PALABRAS_EXCLUSION_BRASIL["Leche"] += [
    "rapadurinha", "cr de leite", "creme de leite", "sh", "coco", "bolinho", "confeito", "bombom",
    "dolce gusto", "activia",
]
PALABRAS_EXCLUSION_BRASIL["Queso"] += ["steak", "quitute", "creme de queijo", "creme maggi", "miojo", "bolinho"]
# Comida preparada de mostrador (rotisería, cafetería) de un súper brasileño: no es producto de la canasta.
PALABRAS_EXCLUSION_BRASIL["Pollo"] = PALABRAS_EXCLUSION_BRASIL.get("Pollo", []) + ["coxinha de frango", "coxinha frango", "risolis", "empadao"]
PALABRAS_EXCLUSION_BRASIL["Café"] = PALABRAS_EXCLUSION_BRASIL.get("Café", []) + ["longo und", "curto und", "capuccino com chantily"]
PALABRAS_EXCLUSION_BRASIL["Manteca"] = PALABRAS_EXCLUSION_BRASIL.get("Manteca", []) + ["couve"]
PALABRAS_EXCLUSION_BRASIL["Mermelada"] = PALABRAS_EXCLUSION_BRASIL.get("Mermelada", []) + ["creme de castanha"]
# Tanda posterior, de la segunda revisión de Stock (Jamón a Yogur): accesorios de higiene/limpieza
# etiquetados "Pino Leche" o similares, comida de mascotas, cosmética y snacks salados con el nombre
# de un componente.
PALABRAS_EXCLUSION_STOCK.setdefault("Jamón", []) ; PALABRAS_EXCLUSION_STOCK.setdefault("Jamón", []) ; PALABRAS_EXCLUSION_STOCK["Jamón"] += ["aceitunas", "pizza", "pizzeta"]
PALABRAS_EXCLUSION_STOCK.setdefault("Leche", []) ; PALABRAS_EXCLUSION_STOCK["Leche"] += [
    "desinfectante", "lavandina", "corp", "corporal", "hidrat", "hidratante", "frutos", "tonico",
    "micelar", "nivea", "limpia", "vidrios", "pino", "limpiador", "pastilla", "pastillas",
]
PALABRAS_EXCLUSION_STOCK.setdefault("Mermelada", []) ; PALABRAS_EXCLUSION_STOCK.setdefault("Mermelada", []) ; PALABRAS_EXCLUSION_STOCK["Mermelada"] += ["pastafrola"]
PALABRAS_EXCLUSION_STOCK.setdefault("Miel", []) ; PALABRAS_EXCLUSION_STOCK["Miel"] += [
    "bebida", "energi", "farofa", "mani", "cacao", "galleta", "galle", "galletita", "arroz", "hindu",
    "manzanilla", "jengibre", "almendras", "estevia", "eucalipto", "locion", "te",
]
PALABRAS_EXCLUSION_STOCK.setdefault("Paleta", []) ; PALABRAS_EXCLUSION_STOCK.setdefault("Paleta", []) ; PALABRAS_EXCLUSION_STOCK["Paleta"] += ["pintor", "candy", "peppa", "duo", "frut", "monthelado"]
PALABRAS_EXCLUSION_STOCK.setdefault("Pan", []) ; PALABRAS_EXCLUSION_STOCK["Pan"] += ["trenzado", "pan?al", "pan?ales", "pan?o", "pan?os", "panal", "panales", "pano", "panos"]
PALABRAS_EXCLUSION_STOCK.setdefault("Pollo", []) ; PALABRAS_EXCLUSION_STOCK["Pollo"] += ["alimento", "alimentos", "cat", "chow", "purina", "corazon", "nonna"]
PALABRAS_EXCLUSION_STOCK.setdefault("Poroto", []) ; PALABRAS_EXCLUSION_STOCK.setdefault("Poroto", []) ; PALABRAS_EXCLUSION_STOCK["Poroto"] += ["hummus"]
PALABRAS_EXCLUSION_STOCK.setdefault("Queso", []) ; PALABRAS_EXCLUSION_STOCK["Queso"] += ["bocaditos", "aceituna", "aceitunas", "galletita", "galletitas", "mbeju", "kit parrillero", "nachos", "pasta", "pizzeta", "ravioles"]
PALABRAS_EXCLUSION_STOCK.setdefault("Sal", []) ; PALABRAS_EXCLUSION_STOCK.setdefault("Sal", []) ; PALABRAS_EXCLUSION_STOCK["Sal"] += ["esmalte"]
PALABRAS_EXCLUSION_STOCK.setdefault("Vino", []) ; PALABRAS_EXCLUSION_STOCK["Vino"] += ["bolsa", "toalla", "frizze", "blue", "espum"]
PALABRAS_EXCLUSION_STOCK.setdefault("Yerba", []) ; PALABRAS_EXCLUSION_STOCK["Yerba"] += ["gin", "tonic"]
PALABRAS_EXCLUSION_STOCK.setdefault("Yogur", []) ; PALABRAS_EXCLUSION_STOCK["Yogur"] += ["chupetin", "galleta", "galletita", "arroz"]

# Palabras que nunca deberían aparecer en un producto de ninguno de los
# componentes de la canasta (higiene, cosmética, mascotas) — se cargan para
# TODOS los componentes. En portugués porque acá el filtro de catálogo
# (Super Muffato) matchea la palabra del componente en cualquier parte del
# nombre y sin esto entran "Sabonete de Erva-Doce" o "Ração ... Frango".
PALABRAS_EXCLUSION_GENERALES = [
    "sabonete", "xampu", "condicionador", "hidratante", "loção", "desodorante",
    "antitranspirante", "amaciante", "dental", "inseticida", "cães", "ração",
    "para gatos", "whiskas", "desod",
]

# Equivalentes en portugués de las exclusiones de arriba, más las que
# aparecieron auditando lo que Super Muffato aprobó solo (2.108 aprobados
# automáticos, ~300 eran de otro producto). Las exclusiones no distinguen
# idioma: se suman a la misma lista de cada componente.
PALABRAS_EXCLUSION_PT = {
    "Aceite": [
        "essencial", "bronzeador", "lubrificante", "atum", "sardinha", "aspargo", "sérum",
        "leave-in", "finalizador", "banho", "tratamento", "kit", "biomassa", "argan",
        "beauty", "elixir", "johnson", "sono", "bifásico",
    ],
    "Azúcar": [
        "zero", "sugar", "adoçante", "energético", "refrigerante", "iogurte", "achocolatado",
        "chocolate", "cerveja", "pão", "chá", "refresco", "suco", "bebida", "cereal", "granola",
        "biscoito", "bolo", "gelatina", "chiclete", "goma", "bala", "algodão", "esfoliante",
        "depilação", "diet",
        "sem açúcar", "sem adição", "néctar", "tônica", "madeleine", "paçoca", "moleque",
    ],
    "Pollo": [
        "empanado", "empanadíssimo", "nuggets", "steak", "hambúrguer", "lasanha", "pizza",
        "capeletti", "ravioli", "calzone", "sopa", "batata", "fricassê", "folhados",
        "hot pocket", "nikuman", "tempero", "vegetal", "vegana", "vegano", "sem frango",
        "salsicha", "patê", "chicken", "requeijão", "catupiry", "cozido",
        "desfiado", "defumado", "salgadinho", "almôndega", "kibe", "linguiça", "pão",
    ],
    "Miel": [
        "pão", "bolo", "mostarda", "vinagre", "granola", "chá", "iogurte", "barra", "cereais",
        "cereal", "whisky", "aveia", "biscoito", "bolacha", "amendoim", "pipoca", "molho",
        "cookie", "suco", "refresco", "gengibre", "licor", "bala", "balas", "tempero",
        "xarope", "cerveja", "chocolate", "castanha",
    ],
    "Yerba": [
        "doce", "finas", "chá", "tempero", "cidreira", "aromáticas", "molho", "cuia",
    ],
    "Asado": [
        "churrasqueira", "carvão", "talheres", "garfo", "prato", "grelha", "noodles",
        "caldo", "coxinha", "hambúrguer", "vegetal", "molho", "suína", "suino", "porco",
    ],
    "Sal": [
        "margarina", "pipoca", "tempero", "batata", "chocolate", "amendoim", "granola",
        "salgadinho", "biscoito", "torrada", "salsicha", "salmão", "sem sal", "com sal",
    ],
    "Leche": [
        "creme", "margarina", "pão", "biscoito", "bicoito", "bolacha", "rosquinha", "bala",
        "caramelos", "barra", "pudim", "condensado", "mistura", "soro", "whey", "sobremesa",
        "ao leite", "fermentado", "muffin", "bolo", "doce de leite", "achocolatado",
        "iogurte", "queijo", "creme corporal", "creme facial",
        "pãozinho", "bebida láctea",
    ],
    "Arroz": [
        "biscoito", "bolacha", "salgadinho", "torrada", "chocolate", "vinagre", "flocão",
        "massa", "bifum", "chips",
    ],
    "Café": [
        "cafeteira", "xícara", "copo", "bebida", "bolo", "iogurte", "refrigerante",
        "chocolate", "mexedor", "filtro de papel", "filtro de café", "aveia", "café da manhã", "láctea",
    ],
    "Jamón": [
        "salgadinho", "fandangos", "pacottini", "empanado", "lasanha", "patê", "pizza",
        "recheado", "biscoito", "bolacha", "sanduíche", "pastel", "hambúrguer", "folhados",
    ],
    "Dulce de leche": [
        "barra", "mousse", "bebida", "iogurte", "biscoito", "bolacha", "recheio", "whey",
        "cappuccino", "sobremesa", "pudim", "sorvete", "picolé", "bombom", "chocolate",
        "cookie", "bolo", "pão", "amendoim", "proteína",
    ],
    "Manteca": [
        "margarina", "pipoca", "repolho", "amendoim", "castanha", "chocolate", "biscoito",
        "bolacha", "pão",
    ],
    "Caldo": [
        "caldo bom", "feijão", "lentilha", "canjica", "feijoada", "feijoadinha", "vapor",
    ],
    "Tomate envasado": ["atum", "sardinha", "sopa"],
    "Pan": ["pizza", "salgadinho", "mistura", "mix", "panetone", "bolo", "queijo"],
    "Fécula de mandioca": ["biscoito", "bolacha", "farofa", "pão", "bolo"],
    "Cerveza": ["taça", "copo", "jogo", "jg", "kit", "abridor"],
    "Huevos": [
        "tempero", "lasanha", "bala", "macarrão", "massa", "páscoa", "brinquedo", "dinossauro",
    ],
    "Vino": [
        "taça", "copo", "mostarda", "quentão", "cebola", "conserva", "vinagrete", "molho",
        "essência",
    ],
    "Poroto": ["caldinho", "tempero", "semente", "sementes"],
    "Carne Picada": ["escondidinho", "purê", "vegetal", "vegana", "vegano", "hambúrguer"],
    "Chorizo": ["pão", "pizza", "lasanha", "molho", "brinquedo", "doce", "pastel", "empanado", "salgadinho"],
    "Pescado": ["vegetal", "tempero", "anzol"],
    "Mayonesa": ["molho", "tempero", "máscara", "sabor", "salgadinho", "batata"],
    "Vinagre": ["vinagrete", "tempero", "limpador", "limpeza", "mostarda", "cebola", "conserva", "batata", "salgadinho", "biscoito"],
    "Harina": ["fermento", "mistura", "premistura", "rosca", "tapioca",
        "mix", "melhorador", "tortilha", "tortilhas",
    ],
    "Dulce de batata": ["sorvete", "essência", "bolo"],
    "Salame": ["pizza", "salgadinho", "biscoito", "bolacha", "pão", "lasanha"],
    "Mortadela": ["pizza", "salgadinho", "biscoito", "bolacha", "pão", "lasanha"],
    "Paleta": ["sorvete", "picolé", "tinta", "pincel", "maquiagem", "sombra", "aquarela"],
    "Espinazo": ["brinquedo"],
    "Lenteja": ["biscoito", "bolacha", "salgadinho", "chips"],
    "Arveja": ["salgadinho", "biscoito"],
    "Yogur": ["iogurteira", "sorvete", "picolé"],
}

# Términos de búsqueda adicionales al nombre del componente (variantes
# regionales de escritura que un sitio puede usar en el nombre real del
# producto, ej. "yogurt" con T en vez de "yogur" — frecuente en Paraguay).
TERMINOS_BUSQUEDA_EXTRA = {
    "Yogur": ["yogurt"],
    "Fécula de mandioca": ["almidón de mandioca", "almidon de mandioca"],
    "Carne Picada": ["carne molida"],
    "Dulce de batata": ["dulce sabor batata"],
    "Tomate envasado": ["extracto de tomate", "pulpa de tomate", "puré de tomate"],
}

# Términos de búsqueda en portugués (idioma="pt"), para comercios de
# Brasil (ver scraping/scrapers/super_muffato.py). "Papas" y "Mandioca"
# quedan sin término en portugués a propósito (decisión del usuario: no
# se buscan en ningún súper de Brasil por ahora).
TERMINOS_PORTUGUES = {
    "Aceite": ["óleo"],
    "Arroz": ["arroz"],
    "Azúcar": ["açúcar"],
    "Café": ["café"],
    "Caldo": ["caldo"],
    "Fécula de mandioca": ["polvilho"],
    "Fideos": ["macarrão"],
    "Galletitas": ["biscoito"],
    "Harina": ["farinha"],
    "Harina de maíz": ["fubá"],
    "Mayonesa": ["maionese"],
    "Sal": ["sal"],
    "Vinagre": ["vinagre"],
    "Yerba": ["erva+mate", "erva+terere"],  # "a+b": las dos palabras, en cualquier orden
    "Caña": ["cachaça"],
    "Cerveza": ["cerveja"],
    "Gaseosa": ["refrigerante"],
    "Jugo Concentrado": ["suco concentrado"],
    "Vino": ["vinho"],
    "Asado": ["costela"],
    "Carne de Cerdo": ["carne de porco"],
    "Carne Picada": ["carne moída"],
    "Espinazo": ["espinhaço"],
    "Paleta": ["paleta suína"],
    "Pescado": ["peixe"],
    "Pollo": ["frango"],
    "Tomate envasado": ["extrato de tomate", "molho de tomate"],
    "Dulce de batata": ["doce de batata-doce"],
    "Mermelada": ["geleia"],
    "Miel": ["mel"],
    "Chorizo": ["linguiça"],
    "Jamón": ["presunto"],
    "Mortadela": ["mortadela"],
    "Salame": ["salame"],
    "Dulce de leche": ["doce de leite"],
    "Huevos": ["ovos"],
    "Leche": ["leite"],
    "Manteca": ["manteiga"],
    "Queso": ["queijo"],
    "Yogur": ["iogurte"],
    "Arveja": ["ervilha"],
    "Lenteja": ["lentilha"],
    "Poroto": ["feijão"],
    "Pan": ["pão"],
}

TIPOS_POR_COMPONENTE = {
    "Aceite": {
        "girasol": ["girasol", "aceite de girasol"],
        "mezcla": ["mezcla", "aceite mezcla", "aceite de mezcla"],
        "maíz": ["maíz", "maiz", "aceite de maíz", "aceite de maiz"],
        "oliva": ["oliva", "aceite de oliva"],
        "canola": ["canola", "aceite de canola"],
    },
    "Arroz": {
        "3/0": ["3/0", "3 / 0", "3 0", "3-0", "3°", "3 cero", "tres cero", "tres ceros", "tresceros", "000"],
        "4/0": ["4/0", "4 / 0", "4 0", "4-0", "4°", "4 cero", "cuatro cero", "cuatro ceros", "cuatroceros", "0000"],
        "integral": ["integral", "integral de arroz", "arroz integral"],
        "parboil": ["parboil", "parboiled", "parbolizado", "parboilizado"],
        "largo fino": ["largo fino", "largo-fino"],
        "guisero": ["guisero", "guiseros"],
    },
    "Azúcar": {
        "blanca": ["blanca", "azúcar blanca", "azucar blanca"],
        "rubia": ["rubia", "azúcar rubia", "azucar rubia"],
        "impalpable": ["impalpable", "azúcar impalpable", "azucar impalpable"],
        "morena": ["morena", "azúcar morena", "azucar morena"],
    },
    "Café": {
        "tostado": ["tostado", "tostada", "café tostado", "cafe tostado"],
        "torrado": ["torrado", "torrada", "café torrado", "cafe torrado"],
        "instantáneo": ["instantáneo", "instantaneo", "instantánea", "instantanea", "café instantáneo", "cafe instantaneo"],
        "molido": ["molido", "café molido", "cafe molido"],
        "grano": ["grano", "en grano", "café en grano", "cafe en grano"],
    },
    "Caldo": {
        "cubito": ["cubito", "cubitos", "caldo en cubito", "caldo en cubitos"],
        "granulado": ["granulado", "granulados", "caldo granulado"],
        "polvo": ["en polvo", "caldo en polvo", "polvo"],
    },
    "Fideos": {
        "tirabuzón": ["tirabuzón", "tirabuzon", "tirabuzones", "fusilli"],
        "tallarín": ["tallarín", "tallarin", "tallarines"],
        "spaghetti": ["spaghetti", "spaguetti", "espagueti", "espaguetis"],
        "mostachol": ["mostachol", "mostacholes"],
        "codito": ["codito", "coditos"],
        "moñito": ["moñito", "monito", "moñitos", "farfalle"],
        "letritas": ["letritas", "letras"],
        "munición": ["munición", "municion", "municiones"],
        "codo": ["codo", "coditos"],
    },
    "Galletitas": {
        "dulces": ["dulces", "dulce", "galletitas dulces"],
        "saladas": ["saladas", "salada", "galletitas saladas"],
        "rellenas": ["rellenas", "rellena", "galletitas rellenas"],
        "agua": ["agua", "galletitas de agua"],
        "integrales": ["integrales", "integral", "galletitas integrales"],
    },
    "Harina": {
        "000": ["000", "3/0", "3 / 0", "3 0", "3-0", "3 cero", "tres cero", "tres ceros", "tresceros", "tres-cero"],
        "0000": ["0000", "4/0", "4 / 0", "4 0", "4-0", "4 cero", "cuatro cero", "cuatro ceros", "cuatroceros", "cuatro-cero"],
        "integral": ["integral", "harina integral"],
        "leudante": ["leudante", "harina leudante", "premezcla leudante"],
        "para pizza": ["para pizza", "pizza", "harina para pizza"],
    },
    "Harina de maíz": {
        "polenta": ["polenta", "harina de maíz para polenta", "harina de maiz para polenta"],
        "amarilla": ["amarilla", "harina de maíz amarilla", "harina de maiz amarilla"],
        "blanca": ["blanca", "harina de maíz blanca", "harina de maiz blanca"],
    },
    "Fécula de mandioca": {
        "fécula": ["fécula", "fecula", "fécula de mandioca", "fecula de mandioca"],
    },
    "Mayonesa": {
        "clásica": ["clásica", "clasica", "tradicional", "mayonesa clásica", "mayonesa clasica"],
        "light": ["light", "liviana", "reducida en calorías", "reducida en calorias"],
        "con limón": ["con limón", "con limon", "limón", "limon"],
    },
    "Sal": {
        "fina": ["fina", "sal fina"],
        "gruesa": ["gruesa", "sal gruesa"],
        "entrefina": ["entrefina", "entre fina", "sal entrefina"],
    },
    "Vinagre": {
        "alcohol": ["alcohol", "vinagre de alcohol"],
        "manzana": ["manzana", "vinagre de manzana"],
        "vino": ["vino", "vinagre de vino"],
    },
    "Yerba": {
        "con palo": ["con palo", "yerba con palo"],
        "sin palo": ["sin palo", "despalada", "yerba sin palo"],
        "suave": ["suave", "yerba suave"],
        "compuesta": ["compuesta", "yerba compuesta"],
    },
    "Lenteja": {
        "común": ["común", "comun", "lenteja común", "lenteja comun"],
        "roja": ["roja", "lenteja roja"],
        "verde": ["verde", "lenteja verde"],
    },
    "Arveja": {
        "seca": ["seca", "arveja seca"],
        "partida": ["partida", "partidas", "arveja partida"],
        "en lata": ["en lata", "lata", "arvejas en lata"],
    },
    "Poroto": {
        "alubia": ["alubia", "poroto alubia"],
        "negro": ["negro", "poroto negro"],
        "colorado": ["colorado", "poroto colorado"],
        "pallares": ["pallar", "pallares", "poroto pallares"],
    },
    "Acelga": {
        "fresca": ["fresca", "acelga fresca"],
        "paquete": ["paquete", "atado", "acelga en atado"],
    },
    "Lechuga": {
        "criolla": ["criolla", "lechuga criolla"],
        "mantecosa": ["mantecosa", "lechuga mantecosa"],
        "capuchina": ["capuchina", "lechuga capuchina"],
    },
    "Tomate": {
        "redondo": ["redondo", "tomate redondo"],
        "perita": ["perita", "tomate perita"],
        "cherry": ["cherry", "tomate cherry"],
        "larga vida": ["larga vida", "larga-vida", "tomate larga vida"],
    },
    "Zanahoria": {
        "común": ["común", "comun", "zanahoria común", "zanahoria comun"],
    },
    "Zapallo": {
        "anco": ["anco", "zapallo anco"],
        "cabutia": ["cabutia", "kabutia", "zapallo cabutia"],
        "plomo": ["plomo", "zapallo plomo"],
    },
    "Cebolla": {
        "blanca": ["blanca", "cebolla blanca"],
        "morada": ["morada", "cebolla morada"],
        "amarilla": ["amarilla", "cebolla amarilla"],
    },
    "Ajo": {
        "blanco": ["blanco", "ajo blanco"],
        "morado": ["morado", "ajo morado"],
    },
    "Choclo": {
        "fresco": ["fresco", "choclo fresco"],
        "en lata": ["en lata", "lata", "choclo en lata"],
        "cremoso": ["cremoso", "choclo cremoso"],
    },
    "Repollo": {
        "blanco": ["blanco", "repollo blanco"],
        "morado": ["morado", "repollo morado"],
    },
    "Morrón": {
        "rojo": ["rojo", "morrón rojo", "morron rojo"],
        "verde": ["verde", "morrón verde", "morron verde"],
        "amarillo": ["amarillo", "morrón amarillo", "morron amarillo"],
    },
    "Papas": {
        "blanca": ["blanca", "papa blanca", "papas blancas"],
        "negra": ["negra", "papa negra", "papas negras"],
        "cepillada": ["cepillada", "papa cepillada"],
    },
    "Mandioca": {
        "fresca": ["fresca", "mandioca fresca"],
    },
    "Manzana": {
        "roja": ["roja", "manzana roja", "red"],
        "verde": ["verde", "manzana verde", "green"],
        "gala": ["gala", "manzana gala"],
        "fuji": ["fuji", "manzana fuji"],
    },
    "Mandarina": {
        "común": ["común", "comun", "mandarina común", "mandarina comun"],
        "okitsu": ["okitsu"],
        "murcott": ["murcott"],
    },
    "Naranja": {
        "común": ["común", "comun", "naranja común", "naranja comun"],
        "ombligo": ["ombligo", "navel", "naranja ombligo"],
        "valencia": ["valencia", "naranja valencia"],
    },
    "Banana": {
        "común": ["común", "comun", "banana común", "banana comun"],
        "ecuatoriana": ["ecuatoriana", "banana ecuatoriana"],
    },
    "Pera": {
        "william": ["william", "williams", "pera william", "pera williams"],
        "packham": ["packham", "pera packham"],
    },
    "Sandía": {
        "común": ["común", "comun", "sandía común", "sandia comun"],
        "sin semilla": ["sin semilla", "sin semillas"],
    },
    "Palta": {
        "hass": ["hass", "palta hass"],
        "fuerte": ["fuerte", "palta fuerte"],
        "común": ["común", "comun", "palta común", "palta comun"],
    },
    "Durazno": {
        "amarillo": ["amarillo", "durazno amarillo"],
        "blanco": ["blanco", "durazno blanco"],
    },
    "Asado": {
        "tira": ["tira", "tira de asado", "asado de tira"],
        "costilla": ["costilla", "costillas", "costilla de asado"],
    },
    "Espinazo": {
        "común": ["común", "comun", "espinazo", "espinazo común"],
    },
    "Paleta": {
        "vacuna": ["vacuna", "carne vacuna", "paleta vacuna"],
    },
    "Carne Picada": {
        "común": ["común", "comun", "carne picada", "picada común", "picada comun"],
        "especial": ["especial", "carne picada especial", "picada especial"],
    },
    "Carne de Cerdo": {
        "paleta": ["paleta", "paleta de cerdo"],
        "bondiola": ["bondiola", "bondiola de cerdo"],
        "costilla": ["costilla", "costillita", "costillas de cerdo"],
        "pulpa": ["pulpa", "pulpa de cerdo"],
    },
    "Pollo": {
        "entero": ["entero", "pollo entero"],
        "pechuga": ["pechuga", "pechugas", "pechuga de pollo"],
        "pata muslo": ["pata muslo", "pata y muslo", "pata-muslo", "patas y muslos"],
        "muslo": ["muslo", "muslos"],
        "alita": ["alita", "alitas", "ala", "alas"],
    },
    "Pescado": {
        "merluza": ["merluza", "filet de merluza", "filete de merluza"],
        "filet": ["filet", "filete", "filetes"],
        "entero": ["entero", "pescado entero"],
    },
    "Jamón": {
        "cocido": ["cocido", "jamón cocido", "jamon cocido"],
        "crudo": ["crudo", "jamón crudo", "jamon crudo"],
        "natural": ["natural", "jamón natural", "jamon natural"],
    },
    "Salame": {
        "picado fino": ["picado fino", "picado-fino"],
        "picado grueso": ["picado grueso", "picado-grueso"],
        "tipo milán": ["tipo milán", "tipo milan", "milan", "milán"],
    },
    "Chorizo": {
        "criollo": ["criollo", "chorizo criollo"],
        "bombón": ["bombón", "bombon", "chorizo bombón", "chorizo bombon"],
        "parrillero": ["parrillero", "chorizo parrillero"],
    },
    "Mortadela": {
        "común": ["común", "comun", "mortadela común", "mortadela comun"],
        "con aceitunas": ["con aceitunas", "aceitunas", "mortadela con aceitunas"],
    },
    "Leche": {
        "entera": ["entera", "leche entera"],
        "descremada": ["descremada", "desnatada", "leche descremada"],
        "parcialmente descremada": ["parcialmente descremada", "semidescremada", "semi descremada", "leche parcialmente descremada"],
        "larga vida": ["larga vida", "larga-vida", "UHT"],
        "en polvo": ["en polvo", "leche en polvo"],
    },
    "Manteca": {
        "con sal": ["con sal", "salada", "manteca con sal"],
        "sin sal": ["sin sal", "sin sal agregada", "manteca sin sal"],
    },
    "Queso": {
        "cremoso": ["cremoso", "queso cremoso", "queijo cremoso"],
        "crema": ["queso crema", "cream cheese", "crema"],
        "rallado": ["rallado", "rallada", "ralado", "queso rallado"],
        "barra": ["queso barra", "en barra", "de barra", "feteado"],
        "clásico": ["clásico", "clasico", "tradicional"],
        "light": ["light", "liviano", "reducido en grasas"],
        "finas hierbas": ["finas hierbas", "hierbas"],
        "por salut": ["por salut", "port salut"],
        "parmesano": ["parmesano", "parmesan", "parmesão"],
        "reggianito": ["reggianito"],
        "mezcla": ["mezcla", "queso rallado mezcla"],
        "pategrás": ["pategrás", "pategras"],
        "tybo": ["tybo"],
        "danbo": ["danbo"],
        "fontina": ["fontina"],
    },
    "Yogur": {
        "entero": ["entero", "yogur entero"],
        "descremado": ["descremado", "yogur descremado"],
        "bebible": ["bebible", "yogur bebible"],
        "firme": ["firme", "yogur firme"],
        "con cereales": ["con cereales", "cereales"],
        "con fruta": ["con fruta", "con frutas"],
    },
    "Dulce de leche": {
        "clásico": ["clásico", "clasico", "tradicional", "dulce de leche clásico", "dulce de leche clasico"],
        "repostero": ["repostero", "dulce de leche repostero"],
        "light": ["light", "liviano", "reducido en calorías", "reducido en calorias"],
    },
    "Pan": {
        "lactal": ["lactal", "pan lactal"],
        "blanco": ["blanco", "pan blanco"],
        "integral": ["integral", "pan integral"],
        "salvado": ["salvado", "pan de salvado"],
    },
    "Mermelada": {
        "frutilla": ["frutilla", "fresa", "mermelada de frutilla"],
        "durazno": ["durazno", "melocotón", "melocoton", "mermelada de durazno"],
        "ciruela": ["ciruela", "mermelada de ciruela"],
        "naranja": ["naranja", "mermelada de naranja"],
        "light": ["light", "reducida en azúcar", "reducida en azucar"],
    },
    "Miel": {
        "pura": ["pura", "miel pura"],
        "multifloral": ["multifloral", "miel multifloral"],
    },
    "Dulce de batata": {
        "común": ["común", "comun", "dulce de batata"],
        "con chocolate": ["con chocolate", "chocolate", "dulce de batata con chocolate"],
    },
    "Tomate envasado": {
        "triturado": ["triturado", "tomate triturado"],
        "perita": ["perita", "tomate perita"],
        "cubeteado": ["cubeteado", "cubeteados", "tomate cubeteado"],
        "entero": ["entero", "tomates enteros", "tomate entero"],
        "puré": ["puré", "pure", "puré de tomate", "pure de tomate"],
    },
    "Huevos": {
        "blancos": ["blancos", "blanco", "huevos blancos"],
        "colorados": ["colorados", "colorado", "huevos colorados"],
    },
    "Gaseosa": {
        "cola": ["cola", "gaseosa cola"],
        "lima limón": ["lima limón", "lima limon", "lima-limón", "lima-limon"],
        "naranja": ["naranja", "gaseosa naranja"],
        "pomelo": ["pomelo", "gaseosa pomelo"],
        "tonica": ["tónica", "tonica", "agua tónica", "agua tonica"],
    },
    "Jugo Concentrado": {
        "naranja": ["naranja", "jugo concentrado de naranja"],
        "manzana": ["manzana", "jugo concentrado de manzana"],
        "multifruta": ["multifruta", "multi fruta", "multifrutas"],
        "limón": ["limón", "limon", "jugo concentrado de limón", "jugo concentrado de limon"],
    },
    "Cerveza": {
        "rubia": ["rubia", "rubio", "cerveza rubia"],
        "roja": ["roja", "cerveza roja"],
        "negra": ["negra", "cerveza negra"],
        "lager": ["lager", "cerveza lager"],
        "ipa": ["ipa", "cerveza ipa"],
    },
    "Vino": {
        "tinto": ["tinto", "vino tinto"],
        "blanco": ["blanco", "vino blanco"],
        "rosado": ["rosado", "rosé", "rose", "vino rosado", "vino rose"],
        "malbec": ["malbec", "vino malbec"],
        "cabernet": ["cabernet", "cabernet sauvignon"],
    },
    "Caña": {
        "común": ["común", "comun", "caña común", "cana comun"],
        "con miel": ["con miel", "caña con miel", "cana con miel"],
    },
}

# Otras formas en que un sitio escribe una marca (las tildes y mayúsculas ya las
# resuelve la normalización; esto es para abreviaturas y variantes).
ALIAS_MARCAS = {
    "Seven Up": ["7UP", "7 Up"],
    "La Paulina": ["L.Paulina", "L. Paulina"],
    "S.T.": ["ST"],
    "Viñas De Balbo": ["Viñas Balbo"],
    "Hellmann's": ["Hellmann", "Hellmanns"],
    # Stock escribe la ñ como "?" ("DON?A ANGELA", "HOGAREN?AS", "DO?A PUPA") y a veces abrevia o se equivoca
    "Hogareñas": ["Hogaren?as", "Hogare?as"],
    "Doña Angela": ["Don?a Angela"],
    "Doña Pupa": ["Do?a Pupa"],
    "Emma's": ["Emma-s"],
    "Bagley": ["Balgey"],
    "Hildebrand": ["Hildebran"],
    "Dulcesar": ["Dul Cesar", "Dul-Cesar"],
    "Arcoiris": ["Arco Iris"],
    "Bauducco": ["Bauduco"],
}


class Command(BaseCommand):
    help = "Carga palabras excluidas, tipos conocidos (con sinónimos) y términos de búsqueda por defecto."

    def handle(self, *args, **options):
        componentes_sin_match = set()
        palabras_creadas = 0
        tipos_creados = 0
        sinonimos_creados = 0
        terminos_creados = 0

        for nombre_componente, palabras in itertools.chain(
            PALABRAS_EXCLUSION.items(), PALABRAS_EXCLUSION_PT.items(), PALABRAS_EXCLUSION_STOCK.items(),
            PALABRAS_EXCLUSION_BRASIL.items(),
        ):
            try:
                componente = ComponenteCanasta.objects.get(nombre=nombre_componente)
            except ComponenteCanasta.DoesNotExist:
                componentes_sin_match.add(nombre_componente)
                continue
            for palabra in palabras:
                _, creada = PalabraExcluida.objects.get_or_create(componente=componente, palabra=palabra)
                palabras_creadas += creada

        for componente in ComponenteCanasta.objects.all():
            for palabra in PALABRAS_EXCLUSION_GENERALES:
                _, creada = PalabraExcluida.objects.get_or_create(componente=componente, palabra=palabra)
                palabras_creadas += creada

        # "Biscoito" (galletita en portugués) solo corresponde al componente Galletitas: en los demás
        # aparece como sabor o ingrediente ("biscoito de mel", "água e sal") y contamina.
        for componente in ComponenteCanasta.objects.exclude(nombre="Galletitas"):
            _, creada = PalabraExcluida.objects.get_or_create(componente=componente, palabra="biscoito")
            palabras_creadas += creada

        for nombre_componente, tipos in TIPOS_POR_COMPONENTE.items():
            try:
                componente = ComponenteCanasta.objects.get(nombre=nombre_componente)
            except ComponenteCanasta.DoesNotExist:
                componentes_sin_match.add(nombre_componente)
                continue
            for valor_tipo, sinonimos in tipos.items():
                tipo, creado = TipoConocido.objects.get_or_create(componente=componente, valor=valor_tipo)
                tipos_creados += creado
                for sinonimo in sinonimos:
                    _, creada = SinonimoTipo.objects.get_or_create(tipo=tipo, texto=sinonimo)
                    sinonimos_creados += creada

        # Término de búsqueda por defecto en español: el propio nombre del componente.
        for componente in ComponenteCanasta.objects.all():
            _, creado = TerminoBusqueda.objects.get_or_create(
                componente=componente, idioma="es", termino=componente.nombre.lower(),
            )
            terminos_creados += creado

        for nombre_componente, terminos_extra in TERMINOS_BUSQUEDA_EXTRA.items():
            try:
                componente = ComponenteCanasta.objects.get(nombre=nombre_componente)
            except ComponenteCanasta.DoesNotExist:
                componentes_sin_match.add(nombre_componente)
                continue
            for termino in terminos_extra:
                _, creado = TerminoBusqueda.objects.get_or_create(
                    componente=componente, idioma="es", termino=termino,
                )
                terminos_creados += creado

        for nombre_componente, terminos_pt in TERMINOS_PORTUGUES.items():
            try:
                componente = ComponenteCanasta.objects.get(nombre=nombre_componente)
            except ComponenteCanasta.DoesNotExist:
                componentes_sin_match.add(nombre_componente)
                continue
            for termino in terminos_pt:
                _, creado = TerminoBusqueda.objects.get_or_create(
                    componente=componente, idioma="pt", termino=termino,
                )
                terminos_creados += creado

        alias_creados = 0
        for nombre_marca, alias in ALIAS_MARCAS.items():
            marca, _ = Marca.objects.get_or_create(nombre=nombre_marca)
            for texto in alias:
                _, creado = AliasMarca.objects.get_or_create(marca=marca, texto=texto)
                alias_creados += creado

        if componentes_sin_match:
            self.stderr.write(self.style.WARNING(
                f"Componentes no encontrados en la base (revisar nombre exacto): {sorted(componentes_sin_match)}"
            ))

        self.stdout.write(self.style.SUCCESS(
            f"Cargado: {palabras_creadas} palabras excluidas, {tipos_creados} tipos conocidos, "
            f"{sinonimos_creados} sinónimos, {terminos_creados} términos de búsqueda nuevos, "
            f"{alias_creados} alias de marca nuevos."
        ))
