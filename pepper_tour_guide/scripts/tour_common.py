"""Pieces shared by the Pepper tour and the simulated tour."""

import os
import re

import rospkg
import rospy
import speech_recognition as sr
from llama_index.core import SimpleDirectoryReader, VectorStoreIndex

CONTEXT_DIR = os.path.join(rospkg.RosPack().get_path("pepper_tour_guide"), "context")


def answer_from_context(question):
    """Answer a visitor's question with retrieval over the context folder.

    The index is rebuilt on every question so the latest camera caption
    written by camera_captioner.py is always included. The folder is small.
    """
    documents = SimpleDirectoryReader(CONTEXT_DIR).load_data()
    query_engine = VectorStoreIndex.from_documents(documents).as_query_engine()
    return str(query_engine.query(question))


def listen(recognizer, timeout=15, phrase_time_limit=8):
    """Record one utterance from the host microphone and transcribe it.

    Returns the transcript in lower case, or None if nothing was understood.
    """
    with sr.Microphone() as source:
        recognizer.adjust_for_ambient_noise(source, duration=0.5)
        rospy.loginfo("Listening...")
        try:
            audio = recognizer.listen(source, timeout=timeout, phrase_time_limit=phrase_time_limit)
            transcript = recognizer.recognize_google(audio)
        except (sr.WaitTimeoutError, sr.UnknownValueError):
            rospy.loginfo("Nothing understood.")
            return None
        except sr.RequestError as e:
            rospy.logerr(f"Speech recognition service failed: {e}")
            return None
    rospy.loginfo(f"Heard: {transcript}")
    return transcript.lower()


def find_location(transcript, locations):
    """Return the first configured location whose name appears in the transcript."""
    if not transcript:
        return None
    for location in locations:
        if re.search(rf"\b{re.escape(location['name'].lower())}\b", transcript):
            return location
    return None
