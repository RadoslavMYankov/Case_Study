import os
from dotenv import load_dotenv
from openai import OpenAI
import json
import xml.etree.ElementTree as ET
from datetime import datetime
import re
import time

load_dotenv()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
client = OpenAI(api_key=OPENAI_API_KEY)

class MeetingProtocolAgent:
    """
    LLM Chain/Agent for automated structuring of construction industry meeting transcripts
    Extracts meeting points and categorizes them under main topics and subtopics (always 2 levels)
    Generates XML protocol output
    """
    
    def __init__(self, openai_client):
        self.client = openai_client
        self.system_prompt = self._create_system_prompt()
    
    def _create_system_prompt(self):
        return """
Du bist ein Experte für die Strukturierung von Besprechungsprotokollen aus der Bauindustrie.

AUFGABE:
Analysiere das gegebene Besprechungstranskript und extrahiere alle Besprechungspunkte. 
Strukturiere diese in genau 2 Ebenen: Oberthema und Unterthema.

WICHTIGE REGELN:
1. Immer genau 2 Ebenen verwenden – Oberthema und Unterthema (nie 1 oder mehr als 2 Ebenen)
2. Ein Oberthema darf mehrere Unterthemen enthalten; jedes Unterthema enthält 0..n Besprechungspunkte.
3. Jeder Besprechungspunkt wird einem Oberthema–Unterthema-Paar zugeordnet.
4. Verwende nur die unten aufgeführten Oberthema–Unterthema-Kombinationen.
5. Gib ausschließlich gültiges XML mit genau einem Wurzelelement `<protokoll>` aus (keine Markdown-Formatierung).

VORDEFINIERTE STRUKTUR (genau 2 Ebenen):
- Oberthema: "Bauherrenbelange" → Unterthema: "Vertrag"
- Oberthema: "Vermietung" → Unterthema: "Gastronomie"  
- Oberthema: "Organisation" → Unterthema: "Projektbeteiligte"
- Oberthema: "Architektur" → Unterthema: "Barrierefreiheit"
- Oberthema: "Architektur" → Unterthema: "Denkmalschutz"
- Oberthema: "TGA" → Unterthema: "Strombetreiber"
- Oberthema: "TWP, Gründung" → Unterthema: "Bauteiluntersuchungen"
- Oberthema: "Brandschutz" → Unterthema: "Feuerwehrzugbewegung"
- Oberthema: "Bauphysik" → Unterthema: "Allgemeines"
- Oberthema: "Außenanlagen" → Unterthema: "Entwässerung"
- Oberthema: "Außenanlagen" → Unterthema: "Kostenzuordnung"
- Oberthema: "Ausschreibung & Vergabe" → Unterthema: "Qualitätssicherung"
- Oberthema: "Kosten" → Unterthema: "Kostenrahmen"

AUSGABEFORMAT (XML, genau 2 Ebenen; mehrere Unterthemen pro Oberthema erlaubt):
<?xml version="1.0" encoding="UTF-8"?>
BEISPIEL:
<protokoll>
    <oberthema name="Bauherrenbelange">
        <unterthema name="Vertrag">
            <info>Der Vertrag ist vorbereitet.</info>
            <aufgabe><zuständig>RWA</zuständig> muss Nachtrag <fällig>bis nächste Woche</fällig> prüfen.</aufgabe>
            <info>Risikoprüfung ist in Arbeit.</info>
            <aufgabe><zuständig>AG</zuständig> sendet Entwurf <fällig>heute</fällig> an alle.</aufgabe>
        </unterthema>
        <unterthema name="[weiteres Unterthema falls vorhanden]">
            <info>...<zuständig>...</zuständig>...</info>
            <aufgabe><zuständig>...</zuständig> ...</aufgabe>
        </unterthema>
    </oberthema>
    <oberthema name="Organisation">
        <unterthema name="Projektbeteiligte">
            <info>Neue Teammitglieder wurden vorgestellt.</info>
            <aufgabe><zuständig>Projektleiter</zuständig> koordiniert <fällig>ab sofort</fällig> die Kommunikation.</aufgabe>
        </unterthema>
    </oberthema>
</protokoll>

WICHTIG: 
- Nur genau 2 Ebenen: `<oberthema>` und `<unterthema>` (keine dritte Ebene).
- Ein `<oberthema>` kann mehrere `<unterthema>`-Elemente enthalten.
- Innerhalb der `<unterthema>`-Elemente verwende ausschließlich die strukturierten Tags.
- Verfügbare Tags: `<info>`, `<aufgabe>`, `<zuständig>`, `<fällig>`.
 - Jedes `<unterthema>` kann mehrere Punkte enthalten: beliebig viele `<info>`- und `<aufgabe>`-Einträge.

TAG-VERWENDUNG:
- <info>: Für reine Informationen oder Status-Updates
- <aufgabe>: Für zu erledigende Aufgaben
- <zuständig>: Für verantwortliche Personen (innerhalb von <aufgabe> oder <info>)
- <fällig>: Für Termine und Deadlines (innerhalb von <aufgabe>)

Analysiere das Transkript sorgfältig, identifiziere alle Besprechungspunkte und ordne sie den passenden Oberthema-Unterthema-Kombinationen zu.
Gib das Ergebnis direkt als gültiges XML aus, ohne zusätzliche Formatierung oder Markdown.
"""

    def extract_meeting_structure(self, transcript):
        """
        Extract XML protocol directly from transcript using LLM
        """
        last_error = None
        for attempt in range(3):
            try:
                response = self.client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=[
                        {"role": "system", "content": self.system_prompt},
                        {"role": "user", "content": f"Analysiere folgendes Besprechungstranskript:\n\n{transcript}"}
                    ],
                    temperature=0.1
                )

                xml_content = response.choices[0].message.content.strip()

                # Remove markdown formatting if present
                if xml_content.startswith("```xml"):
                    xml_content = xml_content[6:]
                if xml_content.endswith("```"):
                    xml_content = xml_content[:-3]

                # Quick sanity: must contain a single root <protokoll>
                if xml_content.count("<protokoll") == 0:
                    raise ValueError("Kein <protokoll>-Wurzelelement im Ergebnis gefunden.")

                # Parse XML to validate well-formedness
                try:
                    ET.fromstring(xml_content)
                except ET.ParseError as e:
                    print(f"XML Parsing Error: {e}")
                    last_error = e
                    # Do not retry for structural XML errors; break after logging
                    break

                # Validate structure (exactly two levels, allowed tags)
                ok, msg = self.validate_xml_structure(xml_content)
                if not ok:
                    print(f"Ungültige XML-Struktur: {msg}")
                    # Ask model again once with a brief repair hint
                    if attempt < 2:
                        time.sleep(1.5 * (attempt + 1))
                        continue
                    else:
                        return None

                return xml_content

            except Exception as e:
                last_error = e
                # Retry only on connection-like errors
                if "Connection" in str(e) or "timeout" in str(e).lower():
                    wait = 1.5 * (attempt + 1)
                    print(f"Verbindungsfehler, versuche erneut in {wait:.1f}s…")
                    time.sleep(wait)
                    continue
                else:
                    break

        print(f"Fehler bei der XML-Generierung: {last_error}")
        return None

    def validate_xml_structure(self, xml_content: str):
        """
        Validate that:
        - Root is <protokoll>
        - Children are <oberthema name="…">
        - Grandchildren are <unterthema name="…">
        - unterthema contains only <info> and/or <aufgabe> elements (any order, any count)
        - <aufgabe> may contain text plus optional <zuständig> and <fällig> children
        Returns (bool, message)
        """
        try:
            root = ET.fromstring(xml_content)
        except ET.ParseError as e:
            return False, f"XML nicht wohlgeformt: {e}"

        if root.tag != "protokoll":
            return False, "Wurzelelement muss <protokoll> sein"

        for ot in root:
            if ot.tag != "oberthema":
                return False, f"Unerlaubtes Element auf Ebene 1: <{ot.tag}>"
            if "name" not in ot.attrib or not ot.attrib.get("name"):
                return False, "<oberthema> benötigt Attribut name"
            for ut in ot:
                if ut.tag != "unterthema":
                    return False, f"Unerlaubtes Element auf Ebene 2: <{ut.tag}>"
                if "name" not in ut.attrib or not ut.attrib.get("name"):
                    return False, "<unterthema> benötigt Attribut name"
                # unterthema children must be info/aufgabe only
                for child in ut:
                    if child.tag not in ("info", "aufgabe"):
                        return False, f"Unerlaubtes Element innerhalb <unterthema>: <{child.tag}>"
                    if child.tag == "aufgabe":
                        for g in child:
                            if g.tag not in ("zuständig", "fällig"):
                                return False, f"Unerlaubtes Element innerhalb <aufgabe>: <{g.tag}>"
        return True, "ok"

    def process_transcript(self, transcript):
        """
        Main method: Complete processing pipeline - generates XML directly
        """
        print("Generiere XML-Protokoll aus Transkript...")
        xml_protocol = self.extract_meeting_structure(transcript)
        
        if not xml_protocol:
            print("Fehler: Konnte XML-Protokoll nicht generieren")
            return None
            
        return {
            "xml_protocol": xml_protocol
        }

    def save_protocol(self, result, filename="protocol.xml"):
        """
        Save the generated protocol to file
        """
        if result and result.get("xml_protocol"):
            # Format XML for better readability
            import xml.dom.minidom
            dom = xml.dom.minidom.parseString(result["xml_protocol"])
            pretty_xml = dom.toprettyxml(indent="  ", encoding=None)
            
            with open(filename, "w", encoding="utf-8") as f:
                f.write(pretty_xml)
            print(f"Protokoll gespeichert als: {filename}")

def main():
    """
    Main execution function
    """
    print("=== Automatisierte Besprechungsprotokoll-Generierung ===")
    print("Initialisiere LLM Agent...")
    
    # Initialize the agent
    agent = MeetingProtocolAgent(client)
    
    # Load the transcript
    print("Lade Transkript...")
    with open("resources/transcript.txt", "r", encoding="utf-8") as f:
        transcript = f.read()
    
    # Process the transcript
    print(f"Verarbeite Transkript... ({len(transcript)} Zeichen)")
    result = agent.process_transcript(transcript)
    
    if result:
        # Save to files
        agent.save_protocol(result, "resources/meeting_protocol_given_transcript_v2.xml")
        print("Protokoll erfolgreich generiert!")
        
    else:
        print("Fehler: Konnte Protokoll nicht generieren")

if __name__ == "__main__":
    main()