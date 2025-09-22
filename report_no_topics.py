import os
from dotenv import load_dotenv
from openai import OpenAI
import json
import xml.etree.ElementTree as ET
from datetime import datetime
import re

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
        </unterthema>
        <unterthema name="[weiteres Unterthema falls vorhanden]"><info>...</info></unterthema>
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

TAG-VERWENDUNG:
- <info>: Für reine Informationen oder Status-Updates
- <aufgabe>: Für zu erledigende Aufgaben
- <zuständig>: Für verantwortliche Personen (innerhalb von <aufgabe>)
- <fällig>: Für Termine und Deadlines (innerhalb von <aufgabe>)

Analysiere das Transkript sorgfältig, identifiziere alle Besprechungspunkte und ordne sie den passenden Oberthema-Unterthema-Kombinationen zu.
Gib das Ergebnis direkt als gültiges XML aus, ohne zusätzliche Formatierung oder Markdown.
"""

    def extract_meeting_structure(self, transcript):
        """
        Extract XML protocol directly from transcript using LLM
        """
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
            
            # Parse XML to validate structure
            try:
                ET.fromstring(xml_content)
                return xml_content
            except ET.ParseError as e:
                print(f"XML Parsing Error: {e}")
                return None
                
        except Exception as e:
            print(f"Fehler bei der XML-Generierung: {e}")
            return None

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
        agent.save_protocol(result, "resources/meeting_protocol_given_transcript.xml")
        print("Protokoll erfolgreich generiert!")
        
    else:
        print("Fehler: Konnte Protokoll nicht generieren")

if __name__ == "__main__":
    main()