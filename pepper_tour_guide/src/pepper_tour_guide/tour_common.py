"""Pieces shared by the tours: speech, listening, retrieval and navigation goals."""

import os
import re

import rospkg
import rospy
import speech_recognition as sr
from llama_index.core import SimpleDirectoryReader, VectorStoreIndex
from move_base_msgs.msg import MoveBaseGoal
from openai import OpenAI
from playsound import playsound

CONTEXT_DIR = os.path.join(rospkg.RosPack().get_path("pepper_tour_guide"), "context")
SPEECH_FILE = os.path.expanduser("~/.ros/pepper_tour_guide/speech.mp3")


class Speaker:
    """Speak through the host speakers with OpenAI TTS, or only log when disabled."""

    def __init__(self, enabled=True, voice="echo"):
        self.enabled = enabled
        self.voice = voice
        self.client = OpenAI() if enabled else None

    def say(self, text):
        rospy.loginfo(f"Robot: {text}")
        if not self.enabled:
            return
        response = self.client.audio.speech.create(model="tts-1", voice=self.voice, input=text)
        os.makedirs(os.path.dirname(SPEECH_FILE), exist_ok=True)
        response.stream_to_file(SPEECH_FILE)
        playsound(SPEECH_FILE)


def make_goal(location, frame="map"):
    """A move_base goal for a configured location (x, y and orientation z, w)."""
    goal = MoveBaseGoal()
    goal.target_pose.header.frame_id = frame
    goal.target_pose.header.stamp = rospy.Time.now()
    goal.target_pose.pose.position.x = location["x"]
    goal.target_pose.pose.position.y = location["y"]
    goal.target_pose.pose.orientation.z = location["z"]
    goal.target_pose.pose.orientation.w = location["w"]
    return goal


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
