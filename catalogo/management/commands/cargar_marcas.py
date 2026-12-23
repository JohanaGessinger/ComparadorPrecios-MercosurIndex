"""
Carga el catálogo de marcas conocidas de Argentina (relevamiento propio de la
cátedra). Se usa como insumo para la detección automática de marca en los
candidatos que trae el scraping por descubrimiento.

Uso: python manage.py cargar_marcas
Idempotente: se puede correr varias veces sin duplicar datos.

Nota: se descartó a mano una fila del archivo original que no era una marca
real, sino un mensaje de carga de la planilla pegado por error
("Recuperando datos. Espere unos segundos e intente...").
"""

from django.core.management.base import BaseCommand

from catalogo.models import Marca

MARCAS_ARGENTINA = [
    "La Anonima", "La Serenisima", "Ilolay", "Manfrey", "Cindor", "Las Tres Niñas", "Casanto",
    "Nesquik", "Biba", "Sancor Bebe", "Silk", "Nido", "Sense", "Vital", "Nan",
    "La Serenísima Clásico", "Ades", "Cabaña Argentina", "Nescao", "Nestle", "Nidina", "Yogurisimo",
    "Tregar", "La Paulina", "Ser", "Casancrem", "Tonadita", "Best", "Vienissima", "La Salteña",
    "Calsa", "Milkaut", "Danette", "La Serenisima C", "Noalsa", "Lactal", "Gran Compra", "Cremigal",
    "Dahi", "Delicias Dorada", "Bimbo", "Danica", "Levex", "La Quesera", "Manty", "Cagnoli",
    "Paty", "Paladini", "Actimel", "El Sol", "Vacalin", "Bimbo Artesano", "Serenito", "Swift",
    "Tibax", "Flanchello", "Finlandia", "Franz", "Activia", "Danonino", "Bocatti", "Punta del Agua",
    "Ponedoras Sur", "Ricrem", "Yogurade", "Ilolay Kids", "San Gotardo", "Doña Aurora", "Barraza",
    "Wapi", "66", "Tres Cruces", "Noly", "Alloa Vanguard", "Flia. Beaudroit", "Coco Iogo", "Dulcor",
    "La Blanqueada", "Fornero", "Canut", "Chiaverini", "Oroweat", "St. Dalfour", "Fargo",
    "La Gioconda", "San Ignacio", "42 / La", "505", "Adler", "Budinchello", "Doina", "Doña Flora",
    "La Huerta Tambo", "Paty Viena", "Santa Rosa", "Union Ganadera", "Azucel", "Morixe", "Favorita",
    "Chacabuco", "Dos Hermanos", "Pureza", "Molinos Ala", "Blancaflor", "Celusal", "Prestopronta",
    "Cachafaz", "Hogareñas", "Maizena", "Frutigran", "Mama Cocina", "Cañuelas", "Egran", "51",
    "Hileret", "Preferido", "Granix", "Wakas", "Chocolino", "Sabores De La V", "Zafrán", "Caserita",
    "Exquisita", "Purisima", "Royal", "Natural Pop", "Quaker", "Alicante", "Chango", "Elio",
    "Don Felipe", "Gallo", "Lisetta", "For Good", "Hojalmar", "Vitina", "Bonavita", "Don Pancho",
    "Knorr", "Riera", "Victoria", "Capullitos Flor", "Catriel", "Formis", "Happy Food", "La Morocha",
    "La Parmesana", "Lucchetti", "Maggi", "Newen", "Tia Maruca", "Dec Alimentos", "El Peoncito",
    "Magica", "Mana", "Naturalsur", "Rie La Huerta", "Bonalma", "Don Marcos", "Ravana", "Redzy",
    "Aleluya", "Arcor", "Doninas", "La Lechera", "Ramoneda", "Rina", "The Happy Snack", "Armonía",
    "Bonafide", "Dos Anclas", "Firenze", "Fructis", "Full Maní", "Golsa", "La Superiora", "Lasfor",
    "Mantecol", "Nestum", "Nutrifoods", "Schar", "Villares", "Virgen", "Zara", "Alco", "Chocoarroz",
    "La Virginia", "Beldent", "Sonrisas", "Chef", "Taragüí", "Pipore", "Playadito", "La Campagnola",
    "Mañanita", "Giacomo", "Cocinero", "Nescafé", "Ledesma", "Canale", "Oreo", "Máximo", "Pehuamar",
    "Pepitos", "Tita", "La Yapa", "Porteñitas", "Yummy", "Smams", "Corper", "Mogul", "Andresito",
    "Heinz", "Verdeflor", "Cachamai", "Rocklets", "Natura", "Pep", "Terrabusi", "Nugaton", "CBSE",
    "Inca", "Casalta", "Dolca", "Bauducco", "Franciscana", "Aguila", "Tofi", "Oliovita",
    "Cuarto Crec", "9 de Oro", "Amanda", "Terepin", "Milka", "Castell", "La Morenita", "Santa María",
    "Gold Mundo", "Cachamate", "La Merced", "La Providencia", "Paseo", "Pozo", "Julicroc", "Tic Tac",
    "Rio Negro", "Union", "La Planta De Café", "Billiken", "Don Satur", "Blue Patna", "El Brocal",
    "La Cumbre", "Okebon", "Rosamonte", "Cadbury", "Cofler", "100 Ducados", "La Toscana",
    "Zuelo", "Lira", "Nobleza Gaucha", "Puglisi", "Tau", "Coffee Mate", "Cofler Block", "Favinco",
    "Helllmanns", "Lee Kum Kee", "Nikitos", "Nucete", "Pico Dulce", "Snuks", "Top Line",
    "Juan Valdez", "Bariloche", "Cabaña Mico", "Godet", "Kit Kat", "Seattles Best", "Starbucks",
    "Vizzio", "Bardas del Neuquén", "Bombonett", "Bon o Bon", "Clovis", "Criollitas", "Dolce Gusto",
    "El Rey del Merengue", "Ferrero Rocher", "Formidable", "Garoto", "Kinder", "Lays", "Nucrem",
    "Romance", "Saint Gottard", "Salus", "Siete Lagos", "Simple", "Suave Unión", "Ala", "Cada Día",
    "Cuquets", "Día", "Don Vicente", "Domino", "El Cosaco", "Hellmann's", "La Serenísima",
    "Legítimo", "Mamá Cocina", "Marolio", "Matarazzo", "Verónica", "Vanguardía", "Vicentín", "YPF",
    "Zorro", "Bagley", "Colun", "Georgalos", "Mayoliva", "Nestlé", "Noel", "Patitas", "Rivadavia",
    "Sancor", "Traviata", "Zucaritas", "Arlistán", "Framsa", "Jorgito", "Manaos", "Marroc",
    "Nevares", "Pipas", "Polvorita", "Rumba", "Toddy", "Vauquita", "Vieníssima", "Villa del Sur",
    "Yerba Mate Rosamonte", "Taragüi", "Cruz de Malta", "La Tranquera", "Piporé", "Aguantadora",
]


MARCAS_BRASIL = [
    "Alfa Y", "Amanhecer", "Ares do Campo", "Artpão", "Bob", "Bogutti",
    "Bolano", "Boni", "Bomtle", "Caballo Dorado", "Cabloco", "Campiello",
    "Canção", "Capone", "Carijó", "Carolina", "Carraro", "Casa de Mãe",
    "Castelo", "Charua", "Chácara do Campo", "Chamyto", "Chico Mineiro", "Conti",
    "Corsini", "Coyote", "Crestani", "Da Fazenda", "Damasco", "Delief",
    "Delverde", "Di Bartolo", "Dór", "Eden Beer", "Elgorriaga", "Estrella Galicia",
    "Femila", "Frireggio", "Garak", "Geriba", "Girassol", "Gusman",
    "Holanda", "Illy", "Italle", "Itasa", "Italo", "JCW",
    "Koller", "La Donna", "La Vieja", "Le Coc", "Le Vida", "Luan",
    "Manke", "Mate Nativo", "Mecklenburguer", "Merba", "Miolar", "Mimassas",
    "Moka Clube", "Moinho Real", "Mu-Mu", "Menininha", "Newbraz", "Ninfa",
    "Olitalia", "Paderi", "Panealba", "Papaá", "Passatempo", "Pacífico Sur",
    "Pense", "Pérgola", "Plier", "Polenguinho", "Ponzan", "Praianinha",
    "Rar", "Rap10", "Ravanal", "Rawen", "Rei da Canastra", "Rei da Mesa",
    "Rei Verde", "Relíquia da Canastra", "Renanta", "Rohden", "Sabor Sul", "Saúde da Terra",
    "Santana", "Starck", "Sucrilhos", "Sulita", "Taquaral", "Taurus Guidara",
    "Taubaiana", "Temperbom", "Terra Mate", "Todeschini", "Tortuguita", "Tunas",
    "Valentina", "Vale da Canastra", "Vittoriale", "We Love", "Whiskas", "Zoo Cartoon",
    "Zuegg", "Zezé",
    "3 Corações",
    "Bella Dica",
    "Bonduelle",
    "CBS",
    "Casa da Cuca",
    "Cerelus",
    "Excelsior",
    "Frimesa",
    "Hemmer",
    "Kanechom",
    "Kisabor",
    "Klain",
    "Kunzler",
    "Lor",
    "Mãe Terra",
    "Miriam",
    "Nutri & Wieder",
    "Petry",
    "Rei Arthur",
    "Seven Boys",
    "Tramontina",
    "Ximango",
    "Zagonel",
    "Doceoli",
]


class Command(BaseCommand):
    help = "Carga el catálogo de marcas conocidas (Argentina y Brasil)."

    def handle(self, *args, **options):
        creadas = 0
        for nombre in MARCAS_ARGENTINA + MARCAS_BRASIL:
            _, creada = Marca.objects.get_or_create(nombre=nombre)
            creadas += creada

        self.stdout.write(self.style.SUCCESS(
            f"Marcas cargadas: {creadas} nuevas (de {len(MARCAS_ARGENTINA) + len(MARCAS_BRASIL)} en la lista)."
        ))
