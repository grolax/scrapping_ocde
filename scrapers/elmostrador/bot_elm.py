import requests
from bs4 import BeautifulSoup
import re
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent

def get_ocde_urls():
    """
    Recorre las 77 páginas de búsqueda de 'ocde' en El Mostrador
    y extrae las URLs de las noticias.
    """
    base_url = "https://www.elmostrador.cl/search/ocde/page/{}/"
    total_pages = 77
    
    # User-Agent coherente para evitar bloqueos
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
        "Referer": "https://www.elmostrador.cl/",
    }
    
    # Variable para almacenar las URLs (usamos set para evitar duplicados)
    urls_encontradas = set()
    
    print(f"--- Iniciando Scraping de URLs (OCDE) ---")
    
    for page_num in range(1, total_pages + 1):
        url = base_url.format(page_num)
        
        try:
            # Realizamos la petición sin time.sleep (rate limit natural por procesamiento)
            response = requests.get(url, headers=headers, timeout=15)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # En El Mostrador, los links de noticias suelen estar en h2, h3 o h4
            # Buscamos enlaces que contengan una fecha en el formato /YYYY/MM/DD/
            page_links = 0
            for a_tag in soup.find_all('a', href=True):
                href = a_tag['href']
                
                # Filtrar enlaces que parecen noticias (tienen fecha)
                if re.search(r'/\d{4}/\d{2}/\d{2}/', href):
                    # Normalizar URL si es relativa
                    full_url = href if href.startswith('http') else f"https://www.elmostrador.cl{href}"
                    
                    if full_url not in urls_encontradas:
                        urls_encontradas.add(full_url)
                        page_links += 1
            
            print(f"[Página {page_num:02d}/{total_pages}] URLs nuevas extraídas: {page_links} | Total acumulado: {len(urls_encontradas)}")
            
        except requests.exceptions.RequestException as e:
            print(f"[Error] No se pudo procesar la página {page_num}: {e}")
            continue

    print(f"\n--- Scraping finalizado ---")
    print(f"Se recolectaron un total de {len(urls_encontradas)} URLs.")
    
    return list(urls_encontradas)

if __name__ == "__main__":
    # Almacenamos el resultado en la variable solicitada
    lista_urls_ocde = get_ocde_urls()
    
    # Guardamos en un archivo para persistencia (opcional, pero recomendado)
    with open(BASE_DIR / "urls_ocde.txt", "w", encoding="utf-8") as f:
        for url in lista_urls_ocde:
            f.write(f"{url}\n")
    
    print(f"Resultados guardados en 'urls_ocde.txt'")
