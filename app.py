import streamlit as st
import pandas as pd
from google import genai
import io
import re

st.set_page_config(page_title="Hoffmann Group AI - TK Prodaja", page_icon="🛠️", layout="wide")

st.title("🛠️ Hoffmann Group AI – Brze ponude i ekvivalenti")
st.markdown("Učitaj cjenik, unesi upit kupca (na našem ili njemačkom jeziku) i dobij tačan prijedlog iz baze.")

with st.sidebar:
    st.header("1. Podešavanja")
    api_key = st.text_input("Unesi Google Gemini API ključ:", type="password", help="Preuzmi besplatno na https://google.com")
    
    st.header("2. Učitaj cjenik (Excel/CSV)")
    uploaded_file = st.file_uploader("Odaberi fajl cjenika", type=["xlsx", "xls", "csv"])
    
    st.info("💡 Aplikacija automatski prevodi tvoj upit na njemački kako bi pronašla tačne artikle u Hoffmann bazi.")

@st.cache_data
def load_data(file):
    if file.name.endswith('.csv'):
        try:
            return pd.read_csv(file, sep=None, engine='python')
        except:
            return pd.read_csv(file, sep=';')
    else:
        return pd.read_excel(file)

if uploaded_file is not None:
    df = load_data(uploaded_file)
    st.success(f"✅ Cjenik uspješno učitan! Ukupno artikala: **{len(df)}**")
    
    with st.expander("Pregledaj prvih 5 redova cjenika i provjeri nazive kolona"):
        st.dataframe(df.head(5))
        
    cols = df.columns.tolist()
    
    idx_sifra = cols.index('profine') if 'profine' in cols else 0
    idx_opis = cols.index('Unnamed: 2') if 'Unnamed: 2' in cols else min(1, len(cols)-1)
    idx_cijena = cols.index('Cat57 Net') if 'Cat57 Net' in cols else min(2, len(cols)-1)

    col1, col2, col3 = st.columns(3)
    with col1:
        col_sifra = st.selectbox("Koja kolona je ŠIFRA artikla?", cols, index=idx_sifra)
    with col2:
        col_opis = st.selectbox("Koja kolona je NAZIV / TEHNIČKI OPIS?", cols, index=idx_opis)
    with col3:
        col_cijena = st.selectbox("Koja kolona je CIJENA?", cols, index=idx_cijena)

    st.divider()

    st.subheader("3. Upit kupca ili lista konkurencije")
    mode = st.radio(
        "Odaberi način rada:",
        ["🔄 Pronađi GARANT & HOLEX ekvivalente (borba protiv konkurencije)", 
         "📋 Sastavi brzu ponudu iz upita kupca",
         "⚙️ Riješi tehnički izazov / preporuči alat"],
        horizontal=True
    )
    
    user_query = st.text_area(
        "Nalijepi tekst emaila, listu alata od konkurencije ili tehnički opis (piši slobodno na našem jeziku):",
        height=150,
        placeholder="Primjer: Treba mi Holex Pro Tap ureznik M8, ili glodalo za čelik fi 12..."
    )
    
    rabat = st.number_input("Dodatni rabat za kupca (%):", min_value=0.0, max_value=50.0, value=0.0, step=1.0)

    if st.button("🚀 Generiši preporuku i ponudu", type="primary"):
        if not api_key:
            st.error("⚠️ Molim te unesi Gemini API ključ u lijevoj traci!")
        elif not user_query.strip():
            st.warning("⚠️ Unesi upit kupca prije pokretanja.")
        else:
            with st.spinner("Prevodi upit na njemački, pretražuje 228.000+ artikala i priprema ponudu..."):
                try:
                    client = genai.Client(api_key=api_key)
                    
                    kw_prompt = f"""
                    Izvuci najvažnije tehničke ključne riječi, brendove i dimenzije za pretragu njemačkog Hoffmann Group kataloga (GARANT/HOLEX) iz sljedećeg upita.
                    Vrati SAMO listu ključnih riječi na njemačkom i originalnom jeziku odvojenu razmacima (bez objašnjenja, bez zareza).
                    Primjer: za "Holex pro tap ureznik M8" vrati: Holex Pro Tap Gewindebohrer M8
                    Upit: {user_query}
                    """
                    kw_response = client.models.generate_content(
                        model='gemini-3.5-flash-lite',
                        contents=kw_prompt
                    )
                    search_terms = kw_response.text.strip()
                    
                    keywords = [w.lower() for w in re.findall(r'\w+', search_terms + " " + user_query) if len(w) > 1]
                    keywords = list(set(keywords))
                    
                    df['combined_search'] = df[col_sifra].astype(str) + " " + df[col_opis].astype(str)
                    df['match_score'] = df['combined_search'].str.lower().apply(
                        lambda x: sum(1 for kw in keywords if kw in x)
                    )
                    
                    filtered_df = df.sort_values(by='match_score', ascending=False).head(80)
                    catalog_context = filtered_df[[col_sifra, col_opis, col_cijena]].to_string(index=False)

                    prompt = f"""
                    Ti si vrhunski prodajni inženjer u kompaniji Hoffmann Group (zadužen za Tuzlanski kanton).
                    Baza artikala je na njemačkom jeziku, a ti odgovaraš na našem jeziku.

                    NAČIN RADA: {mode}
                    UPIT KUPCA:
                    {user_query}

                    DOSTUPNI ARTIKLI IZ CJENIKA (ISKLJUČIVO OVE ŠIFRE SMIJEŠ KORISTITI):
                    {catalog_context}

                    PRAVILA:
                    1. NIKADA ne izmišljaj šifre artikala. Koristi SAMO šifre iz gornje liste. Prevedi njemački naziv artikla na naš jezik u objašnjenju, ali zadrži tačnu šifru.
                    2. Ako postoje i GARANT i HOLEX opcije, obavezno ponudi obje:
                       - **HOLEX** kao cjenovno konkurentnu opciju (za borbu protiv jeftinijih dobavljača).
                       - **GARANT** kao premium opciju (duži vijek trajanja, veći parametri rezanja, niža cijena po komadu obratka).
                    3. Za svaki predloženi artikal navedi: Tačnu šifru, Naziv (preveden + original), Neto cijenu iz cjenika, Cijenu sa dodatnim rabatom od {rabat}%, i kratko prodajno/tehničko objašnjenje.
                    4. Na kraju predloži 1-2 povezana artikla (upsell - prihvat, stezna čaura, mjerni alat) iz iste liste ako postoje.
                    5. Odgovor napiši pregledno u tabelama, spreman za slanje kupcu ili razgovor.
                    """

                    response = client.models.generate_content(
                        model='gemini-3.5-flash-lite',
                        contents=prompt
                    )
                    
                    st.subheader("📊 AI Preporuka i kalkulacija")
                    st.caption(f"🔍 Korištene ključne riječi za pretragu baze: `{search_terms}`")
                    st.markdown(response.text)
                    
                    st.subheader("📑 Filtrirane stavke iz cjenika (za brzi Excel izvoz)")
                    export_df = filtered_df[[col_sifra, col_opis, col_cijena]].head(15).copy()
                    export_df['Cijena_sa_rabatom'] = pd.to_numeric(export_df[col_cijena], errors='coerce') * (1 - rabat/100)
                    st.dataframe(export_df)
                    
                    buffer = io.BytesIO()
                    with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
                        export_df.to_excel(writer, index=False, sheet_name='Ponuda')
                    
                    st.download_button(
                        label="📥 Preuzmi stavke kao Excel (.xlsx)",
                        data=buffer.getvalue(),
                        file_name="Hoffmann_Ponuda_TK.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                    )
                    
                except Exception as e:
                    st.error(f"Došlo je do greške pri komunikaciji sa AI: {e}")

else:
    st.info("👈 Započni tako što ćeš u lijevoj traci unijeti svoj API ključ i učitati Excel/CSV cjenik.")
