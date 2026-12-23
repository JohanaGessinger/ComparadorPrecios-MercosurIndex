from django.db import models


class Pais(models.Model):
    nombre = models.CharField(max_length=60, unique=True)
    codigo_iso = models.CharField("Código ISO", max_length=3, unique=True, help_text="Ej: ARG, BRA, PRY, URY")
    moneda = models.CharField(max_length=10, help_text="Ej: ARS, BRL, PYG, UYU")

    class Meta:
        verbose_name = "País"
        verbose_name_plural = "Países"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class Region(models.Model):
    nombre = models.CharField(max_length=80)
    pais = models.ForeignKey(Pais, on_delete=models.CASCADE, related_name="regiones")

    class Meta:
        verbose_name = "Región"
        verbose_name_plural = "Regiones"
        unique_together = ("nombre", "pais")
        ordering = ["pais__nombre", "nombre"]

    def __str__(self):
        return f"{self.nombre} ({self.pais.codigo_iso})"


class Categoria(models.Model):
    nombre = models.CharField(max_length=80, unique=True)
    descripcion = models.TextField(blank=True)

    class Meta:
        verbose_name = "Categoría"
        verbose_name_plural = "Categorías"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class UnidadMedida(models.Model):
    nombre = models.CharField(max_length=40, unique=True, help_text="Ej: Kilogramo, Litro, Unidad")
    abreviatura = models.CharField(max_length=10, unique=True, help_text="Ej: kg, l, u")

    class Meta:
        verbose_name = "Unidad de medida"
        verbose_name_plural = "Unidades de medida"
        ordering = ["nombre"]

    def __str__(self):
        return self.abreviatura


class ComponenteCanasta(models.Model):
    """
    Un ítem genérico de la canasta (ej: "Arroz", "Leche"), del INDEC o agregado
    por la cátedra. Agrupa a todas las variantes/marcas concretas (Producto) que
    representan ese componente, para poder comparar el más barato sin importar la marca.
    """

    nombre = models.CharField(max_length=80, unique=True)
    categoria = models.ForeignKey(Categoria, on_delete=models.PROTECT, related_name="componentes_canasta")
    descripcion = models.CharField(
        max_length=255, blank=True,
        help_text="Aclaración opcional sobre qué incluye el componente (ej: lentejas, arvejas).",
    )

    class Meta:
        verbose_name = "Componente de la canasta básica"
        verbose_name_plural = "Componentes de la canasta básica"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class Marca(models.Model):
    """
    Catálogo de marcas conocidas, compartido entre todos los componentes y
    comercios (una marca como "Molinos Ala" puede vender arroz y aceite).
    Se usa para reconocer automáticamente la marca de un candidato scrapeado:
    si su nombre contiene una de estas marcas, se la asigna sola; si no
    reconoce ninguna, el candidato queda con marca pendiente para revisión.
    """

    nombre = models.CharField(max_length=100, unique=True)
    pais = models.ForeignKey(
        Pais, null=True, blank=True, on_delete=models.SET_NULL, related_name="marcas",
        help_text="Vacío = marca global/internacional (se prueba en cualquier país). "
                   "Con país = marca local, solo se prueba contra candidatos de ese país "
                   "(ej. marcas paraguayas no se buscan en productos argentinos).",
    )

    class Meta:
        verbose_name = "Marca"
        verbose_name_plural = "Marcas"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class PalabraExcluida(models.Model):
    """
    Palabra que, si aparece en el nombre de un candidato scrapeado buscando
    este componente, indica que NO corresponde a él (ej: buscando "harina",
    descartar los que digan "leudante" o "premezcla").
    """

    componente = models.ForeignKey(ComponenteCanasta, on_delete=models.CASCADE, related_name="palabras_excluidas")
    palabra = models.CharField(max_length=80)

    class Meta:
        verbose_name = "Palabra excluida"
        verbose_name_plural = "Palabras excluidas"
        unique_together = ("componente", "palabra")
        ordering = ["componente__nombre", "palabra"]

    def __str__(self):
        return f"{self.palabra} (excluye de {self.componente})"


class AliasMarca(models.Model):
    """
    Otra forma de escribir una marca en el texto crudo de un sitio, cuando no
    es solo una diferencia de tildes o mayúsculas (eso ya lo resuelve la
    normalización): "7UP" para "Seven Up", "L.Paulina" para "La Paulina",
    "ST" para "S.T.". Detectar cualquiera de los alias asigna la marca.
    """

    marca = models.ForeignKey(Marca, on_delete=models.CASCADE, related_name="alias")
    texto = models.CharField(max_length=100)

    class Meta:
        verbose_name = "Alias de marca"
        verbose_name_plural = "Alias de marca"
        unique_together = ("marca", "texto")
        ordering = ["marca__nombre", "texto"]

    def __str__(self):
        return f"{self.texto} -> {self.marca.nombre}"


class TipoConocido(models.Model):
    """
    Una variante válida dentro de un componente (ej: "3/0" y "4/0" para Arroz).
    El valor es único y compartido entre países/idiomas — para que un filtro
    por tipo junte productos de cualquier comercio que correspondan a lo mismo.
    """

    componente = models.ForeignKey(ComponenteCanasta, on_delete=models.CASCADE, related_name="tipos_conocidos")
    valor = models.CharField(max_length=60, help_text='Ej: "3/0", "integral", "entera"')
    generado_automaticamente = models.BooleanField(
        default=False,
        help_text=(
            "Se creó solo cuando un candidato scrapeado matcheó más de un tipo a la vez "
            "(ej: \"largo fino\" + \"000\"), combinándolos en uno solo. No participa como "
            "candidato individual al detectar tipo de futuros candidatos."
        ),
    )

    class Meta:
        verbose_name = "Tipo conocido"
        verbose_name_plural = "Tipos conocidos"
        unique_together = ("componente", "valor")
        ordering = ["componente__nombre", "valor"]

    def __str__(self):
        return f"{self.componente} - {self.valor}"


class SinonimoTipo(models.Model):
    """
    Una forma alternativa de escribir/reconocer un TipoConocido en el texto
    crudo de un sitio (ej: el tipo "3/0" se reconoce con "3/0", "3 0",
    "tres ceros", "tresceros"...). Varios sinónimos pueden apuntar al mismo tipo.
    """

    tipo = models.ForeignKey(TipoConocido, on_delete=models.CASCADE, related_name="sinonimos")
    texto = models.CharField(max_length=60)

    class Meta:
        verbose_name = "Sinónimo de tipo"
        verbose_name_plural = "Sinónimos de tipo"
        unique_together = ("tipo", "texto")
        ordering = ["tipo__componente__nombre", "tipo__valor", "texto"]

    def __str__(self):
        return f'"{self.texto}" -> {self.tipo}'


class TerminoBusqueda(models.Model):
    """
    Término (en un idioma dado) con el que se busca este componente en el
    sitio de un comercio — ej: Harina se busca con "harina" en español y
    "farinha de trigo" en portugués. El nombre del componente en sí siempre
    queda en español (ComponenteCanasta.nombre); esto es solo para scrapear.
    """

    componente = models.ForeignKey(ComponenteCanasta, on_delete=models.CASCADE, related_name="terminos_busqueda")
    idioma = models.CharField(max_length=5, default="es", help_text='Ej: "es", "pt"')
    termino = models.CharField(max_length=100)

    class Meta:
        verbose_name = "Término de búsqueda"
        verbose_name_plural = "Términos de búsqueda"
        unique_together = ("componente", "idioma", "termino")
        ordering = ["componente__nombre", "idioma"]

    def __str__(self):
        return f"{self.componente} ({self.idioma}): {self.termino}"


class Producto(models.Model):
    nombre = models.CharField(max_length=150)
    slug = models.SlugField(max_length=170, unique=True)
    componente = models.ForeignKey(
        ComponenteCanasta, on_delete=models.PROTECT, related_name="productos",
        help_text="A qué componente de la canasta básica del INDEC representa esta variante/marca concreta.",
    )
    unidad_medida = models.ForeignKey(UnidadMedida, on_delete=models.PROTECT, related_name="productos")
    marca = models.ForeignKey(
        Marca, on_delete=models.PROTECT, related_name="productos", null=True, blank=True,
    )
    tipo = models.ForeignKey(
        TipoConocido, on_delete=models.PROTECT, related_name="productos", null=True, blank=True,
    )
    cantidad_referencia = models.DecimalField(
        max_digits=8, decimal_places=3, default=1,
        help_text="Cantidad de la unidad de medida que se compara (ej: 1 para 1kg, 0.5 para 500g)",
    )
    descripcion = models.TextField(blank=True)
    activo = models.BooleanField(default=True)
    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Producto"
        verbose_name_plural = "Productos"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class Comercio(models.Model):
    class TipoComercio(models.TextChoices):
        SUPERMERCADO = "SUPERMERCADO", "Supermercado"
        MAYORISTA = "MAYORISTA", "Mayorista"
        ALMACEN = "ALMACEN", "Almacén de barrio"
        ORGANISMO_OFICIAL = "OFICIAL", "Organismo oficial"

    nombre = models.CharField(max_length=120)
    tipo = models.CharField(max_length=20, choices=TipoComercio.choices, default=TipoComercio.SUPERMERCADO)
    region = models.ForeignKey(Region, on_delete=models.PROTECT, related_name="comercios")
    sitio_web = models.URLField(blank=True)
    activo = models.BooleanField(default=True)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Comercio"
        verbose_name_plural = "Comercios"
        ordering = ["region__pais__nombre", "nombre"]

    def __str__(self):
        return f"{self.nombre} ({self.pais.codigo_iso})"

    @property
    def pais(self):
        """País del comercio, derivado siempre de su región (no se guarda por separado)."""
        return self.region.pais
