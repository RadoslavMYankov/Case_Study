import whisper
import os

def transcribe_audio(file_path, model_size="base"):
    """
    Transcribe an audio file using OpenAI's Whisper model.

    Parameters:
    - file_path (str): Path to the audio file to be transcribed.
    - model_size (str): Size of the Whisper model to use (e.g., "tiny", "base", "small", "medium", "large").

    Returns:
    - str: The transcribed text.
    """
    # Load the Whisper model
    model = whisper.load_model(model_size)

    # Transcribe the audio file
    result = model.transcribe(file_path)

    # Return the transcribed text
    return result["text"]


if __name__ == "__main__":
    audio_file = "/home/rados/projects/case_study/meeting_2788527.mp4"
    
    print("Starting transcription...")
    transcription = transcribe_audio(audio_file, model_size="base")
    
    # Save to text file
    output_file = "whisper_transcript.txt"
    with open(output_file, "w", encoding="utf-8") as f:
        f.write(transcription)
    
    print(f"Transcription saved to: {output_file}")
    print("\nTranscription Preview:")
    print("-" * 50)
    print(transcription[:500] + ("..." if len(transcription) > 500 else ""))
    print("-" * 50)