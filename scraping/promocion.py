"""
Promueve un CandidatoProducto ya limpio a un Producto real (+ su Precio).
Una sola función, reutilizada por dos caminos: la acción manual del admin
("Promover a Producto") y la promoción automática al scrapear, cuando un
candidato queda con marca, tipo, cantidad y unidad detectados sin ambigüedad.
"""

from __future__ import annotations

from django.utils import timezone
from django.utils.text import slugify


def promover_candidato(candidato) -> bool:
    """
    Intenta promover un candidato a Producto + Precio. Devuelve True si se
    promovió, False si le faltaba marca/tipo/cantidad/unidad (queda como
    estaba, para revisión manual).
    """
    from catalogo.models import Producto
    from precios.models import Precio
    from scraping.limpieza import _normalizar
    from scraping.models import CandidatoProducto
    from scraping.scrapers.base import BaseScraper

    if not (
        candidato.marca_id and candidato.tipo_id
        and candidato.cantidad_referencia and candidato.unidad_medida_id
    ):
        return False

    producto = Producto.objects.filter(
        componente=candidato.componente_buscado,
        marca=candidato.marca,
        tipo=candidato.tipo,
        cantidad_referencia=candidato.cantidad_referencia,
        unidad_medida=candidato.unidad_medida,
    ).first()

    if producto is None:
        slug_base = slugify(candidato.nombre_crudo)
        slug = slug_base
        sufijo = 2
        while Producto.objects.filter(slug=slug).exists():
            slug = f"{slug_base}-{sufijo}"
            sufijo += 1
        producto = Producto.objects.create(
            nombre=candidato.nombre_crudo,
            slug=slug,
            componente=candidato.componente_buscado,
            marca=candidato.marca,
            tipo=candidato.tipo,
            cantidad_referencia=candidato.cantidad_referencia,
            unidad_medida=candidato.unidad_medida,
        )
    else:
        # Ya existía un Producto con esta combinación marca/tipo/cantidad/unidad —
        # antes de sumarle este candidato, chequear contra los que YA se aprobaron
        # para este MISMO comercio que sea de verdad el mismo producto real, y no
        # otro que cayó acá solo porque al catálogo le falta un tipo más específico
        # (ej: "Café - torrado" sin distinguir sabor/variedad). En el mismo comercio,
        # el nombre crudo (normalizado) tiene que ser EXACTAMENTE el mismo texto — si
        # no matchea, es otro producto, no se fusiona solo, queda pendiente de
        # revisión manual. Entre comercios DISTINTOS no se compara nombre: que el
        # mismo Producto se comparta entre comercios es justo el objetivo (comparar
        # precios entre supermercados), cada uno tiene su propio texto de sitio.
        nombre_normalizado = _normalizar(candidato.nombre_crudo)
        otros_del_comercio = CandidatoProducto.objects.filter(
            producto=producto, comercio=candidato.comercio, estado=CandidatoProducto.Estado.APROBADO,
        ).exclude(pk=candidato.pk)
        for otro in otros_del_comercio:
            if _normalizar(otro.nombre_crudo) != nombre_normalizado:
                candidato.motivo_descarte = (
                    f"No se auto-promovió: posible choque con '{otro.nombre_crudo}' "
                    "(mismo comercio, misma marca/tipo/cantidad, pero nombre distinto)."
                )[:100]
                candidato.save(update_fields=["motivo_descarte"])
                return False

    # Si el producto ya tenía un precio de ESTE comercio hoy, no sumar otro — red de
    # seguridad extra (ej: una recorrida vuelve a traer el mismo ítem dos veces el
    # mismo día). Mismo criterio que ya usa actualizar_precios() para su propio modo.
    ya_tiene_precio_hoy = Precio.objects.filter(
        producto=producto, comercio=candidato.comercio, fecha_relevamiento__date=timezone.localdate(),
    ).exists()

    if not ya_tiene_precio_hoy:
        precio_valor = BaseScraper.normalizar_precio(candidato.precio_texto)
        if precio_valor is not None:
            precio_original = (
                BaseScraper.normalizar_precio(candidato.precio_original_texto)
                if candidato.en_oferta and candidato.precio_original_texto else None
            )
            Precio.objects.create(
                producto=producto,
                comercio=candidato.comercio,
                precio=precio_valor,
                moneda=candidato.comercio.pais.moneda,
                disponible=candidato.disponible,
                en_oferta=candidato.en_oferta,
                precio_original=precio_original,
                url_origen=candidato.url_origen,
                imagen_url=candidato.imagen_url,
                fecha_relevamiento=timezone.now(),
            )

    candidato.producto = producto
    candidato.estado = CandidatoProducto.Estado.APROBADO
    candidato.save(update_fields=["producto", "estado"])
    return True
