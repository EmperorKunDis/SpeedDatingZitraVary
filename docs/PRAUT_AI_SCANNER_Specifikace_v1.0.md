# PRAUT AI SCANNER

**Automatizovaný systém pro generování personalizovaných AI integračních prezentací na míru**

> Procesní specifikace & Technický návrh  
> Praut s.r.o. | IČO: 22545107  
> Verze 1.0 | Březen 2026  
> ⚠️ Důvěrné — Interní dokument

---

## 1. Executive Summary

PRAUT AI SCANNER je automatizovaný systém, který na základě jediného vstupu — **fotografie vizitky** — vygeneruje profesionální, plně personalizovanou prezentaci AI integrace pro konkrétní firmu. Systém automaticky identifikuje firmu, získá veřejně dostupná data, analyzuje obor a procesy, vytvoří realistické prognózy a generátor vyprodukuje prezentaci na úrovni top konzultační firmy.

**Cíl: Každý obchodní kontakt se během 2–5 minut od naskenování vizitky promění v profesionální sales materiál s konkrétními čísly a doporučeními.**

---

## 2. Produktová vize

### 2.1 Problém

Většina českých SMB firem nemá kapacitu ani znalosti k vyhodnocení, jak AI ovlivní jejich podnikání. Generální prezentace o AI nepřesvědčí — ředitelé chtějí vidět svá čísla, svůj obor, své procesy. Ruční příprava takové analýzy trvá hodiny až dny.

### 2.2 Řešení

PRAUT AI SCANNER tento proces automatizuje na minuty. Vizitka slouží jako vstupní bod, který spouští kaskádu automatických kroků: identifikace firmy, sběr dat, AI analýza oboru, generování prognóz a produkce finální prezentace.

### 2.3 Unikátní hodnota (USP)

- **100% personalizovaný výstup** — žádné generální slajdy o AI, vše je na míru firmy
- **Realistické prognózy** podložené veřejnými daty (ARES, účetní závěrky, oborové benchmarky)
- **Dvojitá projekce:** trajektorie BEZ AI vs. S AI integrací
- **Vizitka-to-prezentace za < 5 minut**
- **Marketingově dokonalý výstup**, ne technický report

---

## 3. Architektura systému

### 3.1 Celkový tok (Pipeline)

Systém pracuje jako sekvenční pipeline s těmito fázemi:

| Fáze | Vstup | Výstup | Technologie |
|------|-------|--------|-------------|
| **1. OCR & extrakce** | Fotografie vizitky | Strukturovaná data (jméno, firma, IČO, web, email, tel) | Claude Vision API |
| **2. Enrichment** | IČO, název firmy | Obchodní data, obrat, počet zaměstnanců, obor, CZ-NACE | ARES REST API + Web scraping |
| **3. Oborová analýza** | CZ-NACE kód, web firmy | Profil procesních oblastí, automatizační potenciál | Claude API (Sonnet) |
| **4. Prognózy** | Finanční data + oborový profil | Dvojí projekce: bez AI / s AI (5 let) | Claude API + výpočetní modul |
| **5. Branding** | Web firmy, logo | Barevná paleta, logo, vizuální identita klienta | Web scraping + color extraction |
| **6. Generování PPTX** | Všechna data z fází 1–5 | Profesionální prezentace (.pptx) | python-pptx / pptxgenjs |

---

### 3.2 Fáze 1: OCR & Extrakce dat z vizitky

**Vstup**

Fotografie vizitky pořízená mobilním telefonem (libovolná kvalita, úhel, osvětlení).

**Proces**

Obrázek se odesílá do Anthropic API (Claude Vision) s tímto systémovým promptem:

```
SYSTEM: Analyzuj fotografii vizitky. Extrahuj všechny údaje do JSON formátu:
{
  "jmeno": "", "prijmeni": "", "firma": "", "pozice": "",
  "ico": "", "dic": "", "web": "", "email": "",
  "telefon": "", "adresa": ""
}
Pokud některý údaj není přítomen, nastav null.
Pokud IČO není na vizitce, pokus se ho odvodit z názvu firmy.
```

**Výstup (příklad)**

```json
{
  "jmeno": "Jan",
  "prijmeni": "Novák",
  "firma": "Novák Stavby s.r.o.",
  "pozice": "jednatel",
  "ico": "12345678",
  "web": "www.novakstavby.cz",
  "email": "novak@novakstavby.cz",
  "telefon": "+420 777 123 456",
  "adresa": "Cheb, Karlovarský kraj"
}
```

**Fallback logika**

- Pokud IČO není na vizitce → full-text search v ARES podle názvu firmy
- Pokud ani název nevrátí výsledek → manuální zadání IČO přes UI
- Validace IČO: kontrolní číslice (modulární váha) + existence v ARES

---

### 3.3 Fáze 2: Data Enrichment

**Primární zdroj: ARES REST API**

Endpoint: `https://ares.gov.cz/ekonomicke-subjekty-v-be/rest/ekonomicke-subjekty/{ICO}`

ARES API je veřejné, bezplatné a nevyžaduje autentizaci. Vrací JSON s kompletními údaji o subjektu.

| Datový bod | Zdroj | Využití v prezentaci |
|------------|-------|---------------------|
| Obchodní jméno, sídlo, právní forma | ARES | Identifikace, titulka |
| CZ-NACE kód(y) | ARES | Oborová klasifikace → benchmarky |
| Počet zaměstnanců (kategorie) | ARES / Účetní závěrka | Sizing, odhad nákladů |
| Obrat, zisk (poslední 3 roky) | Účetní závěrky (Justice.cz) | Finanční projekce |
| Datum založení | ARES | Kontext zralosti firmy |
| Plátce DPH | ARES | Odhad velikosti |
| Webová stránka (obsah) | Web scraping | Analýza produktů/služeb |
| Logo, barevná paleta | Web scraping | Branding prezentace |

**Sekundární zdroj: Sbírka listin (Justice.cz)**

Pro firmy s povinností zveřejňovat účetní závěrky (většina s.r.o. a všechny a.s.) systém automaticky stáhne poslední dostupné účetní výkazy. Z nich extrahuje klíčové ukazatele: tržby, provozní náklady, personální náklady, EBITDA.

**Terciární zdroj: Web firmy**

Systém provádí automatický scraping webu klienta a extrahuje:

- Popis služeb a produktů (pro kontextualizaci AI doporučení)
- Logo a favicon (pro branding prezentace)
- Primární barvy z CSS / OG image (pro matchování vizuální identity)
- Sociální sítě a kontaktní údaje (pro follow-up)

---

### 3.4 Fáze 3: AI Oborová analýza

**Vstup:** CZ-NACE kód, popis služeb z webu, velikost firmy, region.

**Proces:** Claude API (Sonnet) dostane strukturovaný kontext o firmě a generuje:

1. Identifikaci 5–10 klíčových podnikových procesů typických pro daný obor
2. Hodnocení automatizačního potenciálu každého procesu (1–5)
3. Konkrétní AI nástroje a řešení pro každý proces
4. Odhad časové a finanční úspory
5. Prioritizační matici (quick wins vs. strategické projekty)

**Oborové šablony (příklady)**

| Obor (CZ-NACE) | Typické procesy k automatizaci | Top AI use case |
|-----------------|-------------------------------|-----------------|
| Stavebnictví (F41-43) | Kalkulace, nabídkové řízení, BOZP dokumentace, harmonogramy | AI kalkulace z výkresové dokumentace |
| Pohostinství (I55-56) | Rezervace, menu planning, personalistika, zásoby | AI chatbot pro rezervace + dynamické ceny |
| Výroba (C10-33) | Kvalita, údržba, plánování, logistika | Prediktivní údržba + AI quality control |
| Obchod (G45-47) | Sklad, marketing, zákaznický servis, pricing | AI personalizace + automatický zákaznický servis |
| Služby (M69-75) | Fakturace, komunikace, CRM, reporting | AI asistent pro klienty + automatické reporty |

---

### 3.5 Fáze 4: Generátor prognóz

**Metodika dvojí projekce**

Systém vytváří dvě paralelní 5leté projekce na základě konkrétních dat firmy:

🔴 **TRAJEKTORIE A — „Bez AI":** Zohledňuje rostoucí personální náklady (meziročně ~5–7%), růst konkurence využívající AI, klesající efektivitu při manuálních procesech, tlak na marže z vyšších nákladů.

🟢 **TRAJEKTORIE B — „S AI integrací":** Model počítá s počáteční investicí do AI řešení, postupným náběhem úspor (měsíc 3–12), snížením personální zátěže, zvýšením throughputu a novými revenue streamy.

**Výpočetní model**

Pro každý identifikovaný proces se počítá:

| Metrika | Výpočet | Zdroj dat |
|---------|---------|-----------|
| Časová úspora (hod/měsíc) | Počet zaměstnanců × % času na procesu × míra automatizace | Oborové benchmarky + velikost firmy |
| Finanční úspora (Kč/rok) | Časová úspora × hodinová sazba + přímé úspory | Personální náklady z účetní závěrky |
| ROI (měsíce) | Investice do AI / měsíční úspora | Ceník Praut + kalkulace úspor |
| 5letý kumulativní efekt | Sum(úspora[rok]) - Sum(investice[rok]) | Vše výše |

**Konzervativní přístup**

Všechny prognózy používají konzervativní odhady (dolní kvartil oborových dat). Prezentace explicitně uvádí předpoklady a rozsahy. Nikdy nepřehnané sliby — důvěryhodnost je klíč.

---

### 3.6 Fáze 5: Branding & Vizuální identita

Systém automaticky extrahuje vizuální identitu klienta z jeho webu:

- Primární a sekundární barvy (z CSS, meta tagů, OG images)
- Logo (favicon nebo explicitní logo element)
- Font stack (z CSS) — pro matchování v prezentaci

Prezentace pak používá **dual-branding:** barvy klienta pro hlavičky a pozadí, Praut branding pro konzultační prvky a CTA.

---

### 3.7 Fáze 6: Generování prezentace

**Struktura výsledné prezentace (15–20 slajdů)**

| # | Slajd | Obsah |
|---|-------|-------|
| 1 | Titulka | Logo klienta + Praut, jméno firmy, datum, „Personalizovaná AI analýza" |
| 2 | O firmě (verifikace) | Oficiální údaje z ARES, potvrzení správnosti dat |
| 3 | Váš obor v číslech | Velikost trhu, trendy, AI adopce v oboru (CZ benchmarky) |
| 4 | Svět se mění | Globální AI adopce data, konkrétně v oboru klienta |
| 5–7 | Co AI může v [obor] | 3 slajdy s top automatizačními příležitostmi |
| 8 | Váš současný stav | Odhad současných procesů a nákladů |
| 9 | Prognóza BEZ AI | 5letý graf: rostoucí náklady, klesající konkurenceschopnost |
| 10 | Prognóza S AI | 5letý graf: úspory, růst efektivity, nové příležitosti |
| 11 | Přímé srovnání | Obě trajektorie v jednom grafu — „nůžky" efekt |
| 12–14 | Konkrétní doporučení | 3 prioritní projekty s ROI kalkulací |
| 15 | Implementační roadmapa | Timeline 12 měsíců, fáze, milestony |
| 16 | Investice vs. návratnost | Jasná tabulka: co stojí, co ušetří, kdy se vrátí |
| 17 | Proč Praut | Reference, certifikace, unikátní přístup |
| 18 | Další krok | CTA: bezplatná konzultace, kontakt, QR na booking |

**Kvalitativní standardy**

- Každý slajd obsahuje minimálně 1 vizuální prvek (graf, ikona, diagram)
- Žádné generální „AI je budoucnost" fráze — vše je specifické pro firmu
- Konzistentní typografie: headline font + body font, max 2 fonty
- Dark/light sandwich: tmavá titulka, světlý obsah, tmavé CTA
- Všechna čísla s citací zdroje (ARES, oborový benchmark, účetní závěrka)

---

## 4. Technický stack

### 4.1 Backend (Python / FastAPI)

Celý pipeline běží jako FastAPI aplikace s asynchronním zpracováním přes Celery + Redis. Každá fáze je samostatný task, který může být restartován nezávisle.

| Komponenta | Technologie | Poznámka |
|------------|-------------|----------|
| API framework | FastAPI | Async, automatická dokumentace (Swagger) |
| OCR / Vision | Anthropic Claude API (Vision) | claude-sonnet-4-20250514 pro cost-efficiency |
| AI analýza | Anthropic Claude API | Sonnet pro analýzu, Haiku pro jednoduché extrakce |
| Business data | ARES REST API | Bezplatné, bez autentizace |
| Účetní závěrky | Justice.cz Sbírka listin | Web scraping + PDF parsing |
| Web scraping | httpx + BeautifulSoup4 | Extrakce obsahu a vizuální identity |
| Prezentace | python-pptx | Programatické PPTX generování |
| Task queue | Celery + Redis | Asynchronní zpracování pipeline |
| Databáze | PostgreSQL | Uchování výsledků a historie |
| Storage | S3 / MinIO | Úložiště pro generované soubory |

### 4.2 Frontend (volitelný)

MVP může fungovat přes CLI nebo interní webové rozhraní. Pro produkční nasazení mobilní PWA s kamerovým vstupem:

- Angular PWA (konzistentní se stack Prautu)
- Kamerový vstup pro vizitku přímo z telefonu
- Realtime progress bar (SSE/WebSocket) — uživatel vidí postup pipeline
- Předchozí prezentace + CRM integrace (NekoSvan)

### 4.3 API klíče a služby

| Služba | Typ | Cena | Nutná registrace |
|--------|-----|------|-----------------|
| Anthropic API | Placená | ~$0.30–0.80 / prezentace | Ano (API key) |
| ARES API | Bezplatná | Zdarma | Ne |
| Justice.cz | Veřejná | Zdarma (scraping) | Ne |
| Web scraping | Vlastní | Infra náklady | Ne |

Celkové variabilní náklady na jednu prezentaci: **cca 8–20 Kč** (závisí na složitosti firmy).

---

## 5. Datový model

### 5.1 Hlavní entity

```
ScanSession {
  id: UUID
  created_at: datetime
  status: enum(ocr, enrichment, analysis, prognosis, branding, generating, done, error)

  // Fáze 1: OCR
  business_card_image: binary
  extracted_data: JSON          // jméno, firma, IČO, ...

  // Fáze 2: Enrichment
  ares_data: JSON               // kompletní ARES response
  financial_data: JSON          // tržby, náklady, EBITDA (3 roky)
  web_content: JSON             // extrahovaný obsah webu

  // Fáze 3: Analýza
  industry_profile: JSON        // procesy, potenciál, use cases

  // Fáze 4: Prognózy
  projection_no_ai: JSON        // 5letá projekce bez AI
  projection_with_ai: JSON      // 5letá projekce s AI

  // Fáze 5: Branding
  client_colors: JSON           // primární, sekundární, accent
  client_logo: binary

  // Fáze 6: Výstup
  presentation_file: binary     // .pptx
  pdf_preview: binary           // .pdf
}
```

---

## 6. Kvalitativní safeguards

### 6.1 Přesnost dat

- Všechna finanční data pochází z oficiálních zdrojů (ARES, Justice.cz)
- Každé číslo v prezentaci má citaci zdroje
- Prognózy vždy uvádějí předpoklady a confidence interval
- Pokud data nejsou dostupná, prezentace to řekne a použije oborový průměr

### 6.2 Realistické prognózy

- Vždy konzervativní odhady (čísla na dolním kvartilu rozsahu)
- Žádné „AI sníží náklady o 90%" — reálné oborové benchmarky
- ROI kalkulace zahrnuje implementační náklady, křivku učení, provozní náklady
- Transparentní: pokud AI není vhodná pro nějaký proces, řekneme to

### 6.3 Etické zásady

- Nepoužíváme fear-mongering („Bez AI zkrachujete")
- Prezentujeme AI jako nástroj, ne jako náhradu lidí
- Data klientů zpracováváme v souladu s GDPR
- Vizitky a kontaktní údaje ukládáme pouze se souhlasem

---

## 7. Implementační plán

### 7.1 Fáze vývoje

| Sprint | Týdny | Řešené fáze | Deliverable |
|--------|-------|-------------|-------------|
| Sprint 1 | T1–T2 | OCR + ARES enrichment | Vizitka → strukturovaná firemní data |
| Sprint 2 | T3–T4 | AI analýza + oborové šablony | Generování oborového profilu a doporučení |
| Sprint 3 | T5–T6 | Prognózy + výpočetní modul | Dvojí projekce s grafy |
| Sprint 4 | T7–T8 | PPTX generátor + branding | Kompletní prezentace (MVP) |
| Sprint 5 | T9–T10 | QA + mobilní UI | Produkční verze s PWA |

### 7.2 MVP scope

Minimální viabilní produkt zahrnuje:

- CLI vstup (fotka vizitky nebo manuální IČO)
- ARES enrichment (bez účetních závěrek)
- AI analýza pro 5 hlavních oborů
- Základní PPTX šablona s dynamickým obsahem
- Bez mobilní UI — tu v druhé fázi

---

## 8. Metriky úspěchu

| Metrika | Cílová hodnota | Měření |
|---------|---------------|--------|
| Čas vizitka → prezentace | < 5 minut | Systémový log |
| Přesnost OCR | > 95% na první pokus | Validace proti ARES |
| Konverzní poměr (prezentace → schůzka) | > 30% | CRM tracking |
| Spokojenost s prezentací (interní) | 4.5/5 | Interní review score |
| Náklady na prezentaci | < 20 Kč variabilní | API billing |

---

## 9. Rizika a mitigace

| Riziko | Dopad | Mitigace |
|--------|-------|----------|
| Špatná kvalita fotky vizitky | OCR selhání | Fallback na manuální vstup + validace výsledku |
| Firma nemá data v ARES | Neúplná data | Oborové průměry + transparentní označení odhadů |
| Účetní závěrky nejsou dostupné | Chybí finanční data | Model na základě velikosti a oboru |
| AI halucinace v analýze | Nerealistická doporučení | Structured output + validace proti oborovým šablonám |
| ARES API výpadek | Pipeline spad | Cache + retry logika + fallback na OR.justice.cz |
| GDPR compliance | Právní riziko | Souhlas před zpracováním, data retention policy |

---

## 10. Příští kroky

1. **Validace konceptu:** Manuální vytvoření 3 ukázkových prezentací pro reálné firmy (tento týden)
2. **Technický PoC:** OCR + ARES pipeline jako Python skript (Sprint 1)
3. **PPTX šablona:** Design master template s placeholdery (paralelně se Sprint 1)
4. **MVP:** Funkční end-to-end pipeline (Sprint 1–4)
5. **Produkce:** Mobilní UI + integrace do NekoSvan CRM (Sprint 5)

---

*Dokument připravil: PRAUT AI SCANNER Team*  
*Praut s.r.o. | praut.cz | Březen 2026*
