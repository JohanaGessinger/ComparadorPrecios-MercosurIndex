"""Mapea spider_name (FuenteScraping.spider_name) -> clase de scraper concreta."""

from .atacadao import AtacadaoScraper
from .california_supermercados import CaliforniaSupermercadosScraper
from .cinco_hermanos import CincoHermanosScraper
from .italo import ItaloScraper
from .la_anonima import LaAnonimaScraper
from .multiexpress import MultiExpressScraper
from .stock import StockScraper
from .super_muffato import SuperMuffatoScraper
from .superseis import SuperseisScraper
from .supervivar import SupervivarScraper

SCRAPERS = {
    AtacadaoScraper.spider_name: AtacadaoScraper,
    CaliforniaSupermercadosScraper.spider_name: CaliforniaSupermercadosScraper,
    CincoHermanosScraper.spider_name: CincoHermanosScraper,
    LaAnonimaScraper.spider_name: LaAnonimaScraper,
    ItaloScraper.spider_name: ItaloScraper,
    MultiExpressScraper.spider_name: MultiExpressScraper,
    StockScraper.spider_name: StockScraper,
    SuperMuffatoScraper.spider_name: SuperMuffatoScraper,
    SuperseisScraper.spider_name: SuperseisScraper,
    SupervivarScraper.spider_name: SupervivarScraper,
}


def obtener_clase_scraper(spider_name: str):
    try:
        return SCRAPERS[spider_name]
    except KeyError as exc:
        raise ValueError(
            f"No hay un scraper registrado para spider_name={spider_name!r}. "
            f"Disponibles: {list(SCRAPERS)}"
        ) from exc
