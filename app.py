import streamlit as st
import pandas as pd
from google import genai
import io
import re

st.set_page_config(page_title="Hoffmann Group AI - TK Prodaja", page_icon="🛠️", layout="wide")

st.title("🛠️ Hoffmann Group AI – Brze ponude i ekvivalenti")
st.markdown("Učitaj cjenik, unesi upit kupca ili konkurentske šifre i dobij tačan prijedlog iz baze.")

with st.sidebar:
    st.header("1. Podešavanja")
    api_key = st.text_input("Unesi Google Gemini API ključ:", type="password", help="Preuzmi besplatno na https://google.com")
    
    st.header("2. Učitaj cjenik (Excel/CSV)")
    uploaded_file = st.file_uploader("Odaberi fajl cjenika", type=["xlsx", "xls", "csv"])
    
    st.info("💡 Savjet: Za najbolju brzinu, cjenik treba imati kolone za Šifru, Naziv/Opis i Cijenu.")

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
    col1, col2, col3 = st.columns(3)
    with col1:
        col_sifra = st.selectbox("Koja kolona je ŠIFRA artikla?", cols, index=0)
    with col2:
        col_opis = st.selectbox("Koja kolona je NAZIV / TEHNIČKI OPIS?", cols, index=min(1, len(cols)-1))
    with col3:
        col_cijena = st.selectbox("Koja kolona je CIJENA?", cols, index=min(2, len(cols)-1))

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
        "Nalijepi tekst emaila, listu alata od konkurencije (npr. Sandvik, Seco, Walter, Gühring, Würth) ili tehnički opis:",
        height=150,
        placeholder="Primjer: Kupac traži zamjenu za Gühring svrdlo fi 8.5, 5xD, unutrašnje hlađenje, za obradu čelika C45. Treba mu 10 komada..."
    )
    
    rabat = st.number_input("Dodatni rabat za kupca (%):", min_value=0.0, max_value=50.0, value=0.0, step=1.0)

    if st.button("🚀 Generiši preporuku i ponudu", type="primary"):
        if not api_key:
            st.error("⚠️ Molim te unesi Gemini API ključ u lijevoj traci!")
        elif not user_query.strip():
            st.warning("⚠️ Unesi upit kupca prije pokretanja.")
        else:
            with st.spinner("Pretražujem cjenik i analiziram tehničke specifikacije..."):
                keywords = [w.lower() for w in re.findall(r'\w+', user_query) if len(w) > 1]
                
                df['combined_search'] = df[col_sifra].astype(str) + " " + df[col_opis].astype(str)
                df['match_score'] = df['combined_search'].str.lower().apply(
                    lambda x: sum(1 for kw in keywords if kw in x)
                )
                
                filtered_df = df.sort_values(by='match_score', ascending=False).head(80)
                catalog_context = filtered_df[[col_sifra, col_opis, col_cijena]].to_string(index=False)

                prompt = f"""
                Ti si vrhunski prodajni inženjer u kompaniji Hoffmann Group (zadužen za Tuzlanski kanton).
                Tvoj zadatak je da pomogneš prodajnom predstavniku da pobijedi konkurenciju, uštedi vrijeme i pošalje 100% tačnu ponudu.

                NAČIN RADA: {mode}
                UPIT KUPCA:
                {user_query}

                DOSTUPNI ARTIKLI IZ CJENIKA (ISKLJUČIVO OVE ŠIFRE SMIJEŠ KORISTITI):
                {catalog_context}

                PRAVILA:
                1. NIKADA ne izmišljaj šifre artikala. Koristi SAMO šifre koje se nalaze u gornjoj listi iz cjenika. Ako neki artikal nije na listi, jasno napiši da ga treba provjeriti u punom eShopu.
                2. Ako postoje i GARANT i HOLEX opcije, obavezno ponudi obje:
                   - **HOLEX** kao cjenovno konkurentnu opciju (za borbu protiv jeftinijih dobavljača).
                   - **GARANT** kao premium opciju (duži vijek trajanja, veći parametri rezanja, niža cijena po komadu obratka).
                3. Za svaki predloženi artikal navedi: Tačnu šifru, Naziv, Jediničnu cijenu iz cjenika, Cijenu sa rabatom od {rabat}%, i kratko prodajno/tehničko objašnjenje zašto je to pravi izbor za kupca.
                4. Na kraju predloži 1-2 povezana artikla (upsell - npr. odgovarajući prihvat, steznu čauru, mjerni alat) iz iste liste ako postoje, kako bi se povećala vrijednost ponude.
                5. Odgovor napiši jasno, pregledno u tabelama, na našem jeziku, spremno da prodavac može odmah iskoristiti u razgovoru ili ponudi.
                """

                try:
                    client = genai.Client(api_key=api_key)
                    response = client.models.generate_content(
                        model='gemini-2.5-flash',
                        contents=prompt
                    )
                    
                    st.subheader("📊 AI Preporuka i kalkulacija")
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
