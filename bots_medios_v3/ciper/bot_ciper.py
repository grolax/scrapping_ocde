import requests
from bs4 import BeautifulSoup
import json
import re
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent

def scrape_ciper():
    """
    Recorre las 9 páginas de búsqueda de 'ocde' en CIPER Chile
    y extrae la información básica de cada artículo (Título, URL y Fecha).
    """
    base_url = "https://www.ciperchile.cl/page/{}/?s=ocde"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    }
    
    all_results = []
    
    print("--- Iniciando Scraping de CIPER Chile (OCDE) ---")
    
    for page_num in range(1, 10):
        url = base_url.format(page_num)
        print(f"Procesando página {page_num}/9...")
        
        try:
            response = requests.get(url, headers=headers, timeout=15)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Los bloques de noticias están en divs con p-4
            articles = soup.find_all('div', class_='p-4')
            
            page_items = 0
            for article in articles:
                # 1. Título y Link (El link correcto es el que envuelve al H3)
                title_tag = article.find('h3', class_='article__text article__text--title')
                if not title_tag:
                    continue
                
                title = title_tag.get_text(strip=True)
                
                # Buscamos el anchor que contiene este H3
                link_tag = title_tag.find_parent('a', href=True)
                
                # Si no lo envuelve, buscamos de forma más agresiva en el contenedor
                if not link_tag:
                    all_links = article.find_all('a', href=True)
                    for l in all_links:
                        # Buscamos links que tengan el patrón de fecha (noticias)
                        if re.search(r'/\d{4}/\d{2}/', l['href']) and len(l['href'].split('/')) > 5:
                            link_tag = l
                            break

                link = link_tag['href'] if link_tag else None
                
                # 2. Fecha
                date_tag = article.find('p', class_='article__text article__text--date my-2')
                date = date_tag.get_text(strip=True) if date_tag else None
                
                if title and link and re.search(r'/\d{4}/\d{2}/', link):
                    all_results.append({
                        "title": title,
                        "url": link,
                        "date": date,
                        "source": "CIPER Chile"
                    })
                    page_items += 1
            
            print(f"-> Página {page_num}: {page_items} artículos extraídos.")
            
        except Exception as e:
            print(f"\nError en página {page_num}: {e}")
            continue
            
    print(f"\n--- Scraping finalizado ---")
    print(f"Se recolectaron un total de {len(all_results)} artículos únicos.")
    
    output_file = BASE_DIR / "urls_ciper_ocde.json"
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(all_results, f, ensure_ascii=False, indent=4)
    
    print(f"Resultados guardados en '{output_file}'")

if __name__ == "__main__":
    scrape_ciper()
