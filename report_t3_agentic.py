import os
from dotenv import load_dotenv
from openai import OpenAI
import xml.etree.ElementTree as ET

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
        self.identified_topics = None
    
    def _create_topic_identification_prompt(self):
        return """
Du bist ein Experte für die Bauindustrie und Besprechungsanalyse.

AUFGABE:
Analysiere das gegebene Besprechungstranskript und identifiziere die relevanten Oberthemen und Unterthemen.

WICHTIGE REGELN:
1. Identifiziere nur allgemeine Oberthemen aus der Bauindustrie (z. B. Rechtliches, Kostenanalyse, Baugenehmigungen, Architektur, Technik, Terminplanung, Organisation, Qualitätssicherung, Sicherheit, Nachhaltigkeit, etc.).
2. Für jedes Oberthema identifiziere spezifische Fachbereiche als Unterthemen, aber NICHT konkrete Bauteile.
3. Beispiele für gute Unterthemen: unter "Architektur" → "Raumplanung", "Fassadengestaltung", "Barrierefreiheit"; unter "Technik" → "Heizung/Lüftung", "Elektroinstallation", "Sanitärtechnik".
4. Vermeide zu spezifische Unterthemen wie "Fenster OG2" oder "Aufzug Schacht A".
5. Gib nur die Themenstruktur aus, keine Besprechungspunkte.

AUSGABEFORMAT:
Gib die Struktur als einfache Liste aus:
- Oberthema: [Name]
  - Unterthema: [Name]
  - Unterthema: [Name]
- Oberthema: [Name]
  - Unterthema: [Name]

Analysiere das Transkript und identifiziere die relevanten Themen.
"""

    def _create_structured_system_prompt(self, topics_structure):
        predefined_structure = "\n".join([
            f'- Oberthema: "{topic}" → Unterthema: "{subtopic}"'
            for topic, subtopics in topics_structure.items()
            for subtopic in subtopics
        ])
        
        return f"""
Du bist ein Experte für die Strukturierung von Besprechungsprotokollen aus der Bauindustrie.

AUFGABE:
Analysiere das gegebene Besprechungstranskript und extrahiere alle Besprechungspunkte. 
Strukturiere diese in genau 2 Ebenen: Oberthema und Unterthema.

WICHTIGE REGELN:
1. Immer genau 2 Ebenen verwenden - Oberthema und Unterthema (nie 1 oder mehr als 2 Ebenen)
2. Ein Oberthema darf mehrere Unterthemen enthalten; jedes Unterthema enthält 0..n Besprechungspunkte.
3. Jeder Besprechungspunkt wird einem Oberthema-Unterthema-Paar zugeordnet.
4. Verwende nur die unten aufgeführten Oberthema-Unterthema-Kombinationen.
5. Gib ausschließlich gültiges XML mit genau einem Wurzelelement `<protokoll>` aus (keine Markdown-Formatierung).

VORDEFINIERTE STRUKTUR (genau 2 Ebenen):
{predefined_structure}

AUSGABEFORMAT (XML, genau 2 Ebenen; mehrere Unterthemen pro Oberthema erlaubt):
<?xml version="1.0" encoding="UTF-8"?>
BEISPIEL:
<protokoll>
    <oberthema name="Organisation">
        <unterthema name="Projektkoordination">
            <info>Neue Teammitglieder wurden vorgestellt.</info>
            <aufgabe><zuständig>Projektleitung</zuständig> koordiniert <fällig>ab sofort</fällig> die Kommunikation.</aufgabe>
        </unterthema>
    </oberthema>
    <oberthema name="Architektur">
        <unterthema name="Barrierefreiheit">
            <info>Prüfung der Zugänglichkeitsstandards erforderlich.</info>
        </unterthema>
    </oberthema>
    <oberthema name="Rechtliches">
        <unterthema name="Baugenehmigungen">
            <aufgabe><zuständig>Bauherr</zuständig> reicht <fällig>bis Ende des Monats</fällig> Nachträge ein.</aufgabe>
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

    def identify_topics_from_transcript(self, transcript):
        """
        First pass: Identify relevant topics and subtopics from the transcript
        """
        try:
            print("Ersten Durchgang: Identifiziere Themen und Unterthemen...")
            response = self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": self._create_topic_identification_prompt()},
                    {"role": "user", "content": f"Analysiere folgendes Besprechungstranskript und identifiziere die relevanten Themen:\n\n{transcript}"}
                ],
                temperature=0.1
            )
            
            topics_text = response.choices[0].message.content.strip()
            print("Identifizierte Themenstruktur:")
            print(topics_text)
            
            # Parse the topics structure
            topics_structure = self._parse_topics_structure(topics_text)
            self.identified_topics = topics_structure
            return topics_structure
            
        except Exception as e:
            print(f"Fehler bei der Themenidentifikation: {e}")
            return None

    def _parse_topics_structure(self, topics_text):
        """
        Parse the topics structure from the LLM response
        """
        topics_structure = {}
        current_topic = None
        
        for line in topics_text.split('\n'):
            line = line.strip()
            if line.startswith('- Oberthema:'):
                current_topic = line.replace('- Oberthema:', '').strip().strip('"[]')
                topics_structure[current_topic] = []
            elif line.startswith('  - Unterthema:') and current_topic:
                subtopic = line.replace('  - Unterthema:', '').strip().strip('"[]')
                topics_structure[current_topic].append(subtopic)
        
        return topics_structure

    def extract_meeting_structure(self, transcript):
        """
        Extract XML protocol directly from transcript using LLM with structured prompt
        """
        if not self.identified_topics:
            raise ValueError("Themen müssen zuerst identifiziert werden. Rufe identify_topics_from_transcript() auf.")
        
        try:
            print("Zweiten Durchgang: Generiere strukturiertes XML-Protokoll...")
            # Generate structured system prompt based on identified topics
            structured_prompt = self._create_structured_system_prompt(self.identified_topics)
            
            response = self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": structured_prompt},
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
        Main method: Two-pass processing pipeline - first identify topics, then generate XML
        """
        print("=== Zweistufiger Verarbeitungsprozess ===")
        
        # Pass 1: Identify topics and subtopics
        topics_structure = self.identify_topics_from_transcript(transcript)
        if not topics_structure:
            print("Fehler: Konnte Themen nicht identifizieren")
            return None
        
        print(f"Identifizierte {len(topics_structure)} Oberthemen mit insgesamt {sum(len(subtopics) for subtopics in topics_structure.values())} Unterthemen")
        
        # Pass 2: Generate XML protocol with structured prompt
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
        agent.save_protocol(result, "resources/meeting_protocol_agentic.xml")
        print("Protokoll erfolgreich generiert!")
        
    else:
        print("Fehler: Konnte Protokoll nicht generieren")

if __name__ == "__main__":
    main()