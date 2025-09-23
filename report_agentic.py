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
    
    def __init__(self, openai_client, previous_protocols=None):
        self.client = openai_client
        self.previous_protocols = previous_protocols
        if self.previous_protocols is None:
            self.identified_topics = None
        else:
            self.identified_topics = self._load_previous_topics(previous_protocols)

    def _load_previous_topics(self, protocols):
        """
        Load topics and subtopics from previous protocols
        """
        topics_structure = {}
        for protocol in protocols:
            try:
                tree = ET.parse(protocol)
                root = tree.getroot()
                for ob in root.findall('oberthema'):
                    topic_name = ob.get('name')
                    if topic_name not in topics_structure:
                        topics_structure[topic_name] = []
                    subtopics = [ut.get('name') for ut in ob.findall('unterthema')]
                    for subtopic in subtopics:
                        if subtopic not in topics_structure[topic_name]:
                            topics_structure[topic_name].append(subtopic)
                print(f"Geladene Themenstruktur aus {protocol}: {len([s for subtopics in topics_structure.values() for s in subtopics])} Unterthemen in {len(topics_structure)} Oberthemen")
            except Exception as e:
                print(f"Fehler beim Laden von {protocol}: {e}")
                continue
        return topics_structure

    def _create_topic_identification_prompt(self):
        previous_topics_info = ""
        if self.identified_topics:
            existing_structure = "\n".join([
                f"- {topic}: {', '.join(subtopics)}"
                for topic, subtopics in self.identified_topics.items()
            ])
            previous_topics_info = f"""
BEREITS BEKANNTE THEMENSTRUKTUR AUS VORHERIGEN PROTOKOLLEN:
{existing_structure}

WICHTIG: Verwende diese bestehenden Themen wo möglich. Füge nur NEUE Themen hinzu, wenn das Transkript Inhalte enthält, die nicht in die bestehende Struktur passen.
"""
        
        return f"""
Du bist ein Experte für die Bauindustrie und Besprechungsanalyse.

AUFGABE:
Analysiere das gegebene Besprechungstranskript und identifiziere die relevanten Oberthemen und Unterthemen.
{previous_topics_info}

WICHTIGE REGELN:
1. Identifiziere nur allgemeine Oberthemen aus der Bauindustrie (z. B. Rechtliches, Kostenanalyse, Baugenehmigungen, Architektur, Technik, Terminplanung, Organisation, Qualitätssicherung, Sicherheit, Nachhaltigkeit, etc.).
2. Für jedes Oberthema identifiziere spezifische Fachbereiche als Unterthemen, aber NICHT konkrete Bauteile.
3. Beispiele für gute Unterthemen: unter "Architektur" → "Raumplanung", "Fassadengestaltung", "Barrierefreiheit"; unter "Technik" → "Heizung/Lüftung", "Elektroinstallation", "Sanitärtechnik".
4. Vermeide zu spezifische Unterthemen wie "Fenster OG2" oder "Aufzug Schacht A".
5. Gib nur die Themenstruktur aus, keine Besprechungspunkte.
6. Priorisiere BESTEHENDE Themen aus vorherigen Protokollen und füge nur bei Bedarf neue hinzu.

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
        print(f"DEBUG: topics_structure eingegangen: {topics_structure}")
        print(f"DEBUG: Anzahl Topics: {len(topics_structure) if topics_structure else 0}")
        
        predefined_structure = "\n".join([
            f'- Oberthema: "{topic}" → Unterthema: "{subtopic}"'
            for topic, subtopics in topics_structure.items()
            for subtopic in subtopics
        ])

        print("=" * 60)
        print("VERWENDETE VORDEFINIERTE STRUKTUR FÜR XML-GENERIERUNG:")
        print("=" * 60)
        if predefined_structure:
            print(predefined_structure)
        else:
            print("WARNUNG: Keine Struktur vorhanden!")
        print("=" * 60)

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
            new_topics_structure = self._parse_topics_structure(topics_text)
            
            # Merge with existing topics from previous protocols
            merged_topics = self._merge_topics_with_existing(new_topics_structure)
            self.identified_topics = merged_topics
            return merged_topics
            
        except Exception as e:
            print(f"Fehler bei der Themenidentifikation: {e}")
            return None

    def _parse_topics_structure(self, topics_text):
        """
        Parse the topics structure from the LLM response - robust parsing
        """
        print("DEBUG: Parsing topics from LLM response:")
        print(f"DEBUG: topics_text = '{topics_text}'")
        
        topics_structure = {}
        current_topic = None
        
        for line in topics_text.split('\n'):
            line = line.strip()
            print(f"DEBUG: Processing line: '{line}'")
            
            # Check for various formats of Oberthema
            if line.startswith('- Oberthema:') or line.startswith('**Oberthema:') or 'Oberthema' in line and ':' in line:
                # Extract topic name after colon, remove quotes and brackets
                topic_part = line.split(':', 1)[1] if ':' in line else line
                current_topic = topic_part.strip().strip('"[]\'*')
                if current_topic:
                    topics_structure[current_topic] = []
                    print(f"DEBUG: Found Oberthema: '{current_topic}'")
            
            # Check for various formats of Unterthema
            elif ('Unterthema' in line or line.startswith('  - ')) and current_topic:
                # Handle different formats
                if 'Unterthema:' in line:
                    subtopic_part = line.split('Unterthema:', 1)[1]
                elif line.startswith('  - '):
                    subtopic_part = line[4:]  # Remove '  - '
                else:
                    continue
                    
                subtopic = subtopic_part.strip().strip('"[]\'*')
                if subtopic and subtopic not in topics_structure[current_topic]:
                    topics_structure[current_topic].append(subtopic)
                    print(f"DEBUG: Added Unterthema: '{subtopic}' to '{current_topic}'")
        
        print(f"DEBUG: Final parsed topics_structure: {topics_structure}")
        return topics_structure

    def _merge_topics_with_existing(self, new_topics):
        """
        Merge newly identified topics with existing ones from previous protocols
        """
        if not self.identified_topics:
            print("Keine vorherigen Themen vorhanden - verwende neue Themenstruktur")
            return new_topics
            
        merged_topics = self.identified_topics.copy()
        added_topics = 0
        added_subtopics = 0
        
        for topic, subtopics in new_topics.items():
            if topic not in merged_topics:
                # Completely new topic
                merged_topics[topic] = subtopics
                added_topics += 1
                added_subtopics += len(subtopics)
                print(f"Neues Oberthema hinzugefügt: '{topic}' mit {len(subtopics)} Unterthemen")
            else:
                # Topic exists, check for new subtopics
                existing_subtopics = merged_topics[topic]
                for subtopic in subtopics:
                    if subtopic not in existing_subtopics:
                        merged_topics[topic].append(subtopic)
                        added_subtopics += 1
                        print(f"Neues Unterthema hinzugefügt: '{subtopic}' unter '{topic}'")
        
        print(f"Themen-Merge abgeschlossen: {added_topics} neue Oberthemen, {added_subtopics} neue Unterthemen")
        return merged_topics

    def extract_meeting_structure(self, transcript):
        """
        Extract XML protocol directly from transcript using LLM with structured prompt
        """
        print(f"DEBUG: self.identified_topics = {self.identified_topics}")
        
        if not self.identified_topics:
            raise ValueError("Themen müssen zuerst identifiziert werden. Rufe identify_topics_from_transcript() auf.")
        
        try:
            print("Zweiten Durchgang: Generiere strukturiertes XML-Protokoll...")
            print(f"DEBUG: Übergebe topics_structure an _create_structured_system_prompt: {self.identified_topics}")
            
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
        
        # If we have previous protocols, they're already loaded in __init__
        if self.identified_topics:
            print(f"Verwende existierende Themenstruktur aus vorherigen Protokollen: {len(self.identified_topics)} Oberthemen")
        
        # Pass 1: Identify topics and subtopics (will merge with existing if available)
        topics_structure = self.identify_topics_from_transcript(transcript)
        if not topics_structure:
            print("Fehler: Konnte Themen nicht identifizieren")
            return None
        
        total_subtopics = sum(len(subtopics) for subtopics in topics_structure.values())
        print(f"Finale Themenstruktur: {len(topics_structure)} Oberthemen mit insgesamt {total_subtopics} Unterthemen")
        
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
    
    # Check for previous protocols to learn from
    previous_protocols = []
    
    if previous_protocols:
        print(f"Verwende {len(previous_protocols)} vorherige Protokolle als Basis für Themenstruktur:")
        for protocol in previous_protocols:
            print(f"  - {protocol}")
    
    # Initialize the agent with previous protocols
    agent = MeetingProtocolAgent(client, previous_protocols if previous_protocols else None)
    
    # Load the transcript
    print("Lade Transkript...")
    with open("resources/transcript.txt", "r", encoding="utf-8") as f:
        transcript = f.read()
    
    # Process the transcript
    print(f"Verarbeite Transkript... ({len(transcript)} Zeichen)")
    result = agent.process_transcript(transcript)
    
    if result:
        # Save to files
        agent.save_protocol(result, "resources/meeting_protocol_agentic_v2.xml")
        print("Protokoll erfolgreich generiert!")
        
    else:
        print("Fehler: Konnte Protokoll nicht generieren")

if __name__ == "__main__":
    main()