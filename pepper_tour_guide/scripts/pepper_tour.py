#!/usr/bin/env python3
"""Guide visitors around campus with the Pepper robot.

Pepper introduces itself, asks where to go, sends a navigation goal to
the matching place, describes it and answers questions from the context
folder until nobody asks anything, then offers another place.

Pepper speaks through naoqi_driver's /speech topic. Its own microphone is
unreliable through ROS (see the README), so a host microphone is used and
muted while Pepper talks, to avoid hearing itself.
"""

import subprocess
import time

import qi
import rospy
import speech_recognition as sr
from geometry_msgs.msg import PoseStamped
from std_msgs.msg import String

from pepper_tour_guide.tour_common import answer_from_context, find_location, listen

ARRIVAL_WAIT = 2.0  # s; goals go to move_base_simple, which gives no result to wait on
MAX_SILENT_TURNS = 2


class PepperTour:
    def __init__(self):
        rospy.init_node("pepper_tour")
        self.texts = rospy.get_param("~texts")
        self.locations = rospy.get_param("~locations")
        self.mic_source = str(rospy.get_param("~mic_source", "3"))
        self.goal_frame = rospy.get_param("~goal_frame", "base_footprint")
        pepper_ip = rospy.get_param("~pepper_ip")

        self.pub_speech = rospy.Publisher("/speech", String, queue_size=10)
        self.pub_goal = rospy.Publisher("/move_base_simple/goal", PoseStamped, queue_size=10)
        self.recognizer = sr.Recognizer()

        self.session = qi.Session()
        self.session.connect(f"tcp://{pepper_ip}:9559")
        self.speakers_playing = False
        audio_device = self.session.service("ALAudioDevice")
        self.signal_id = audio_device.speakersPlaying.connect(self.on_speakers)
        time.sleep(1)  # let the publishers connect

    def on_speakers(self, playing):
        self.speakers_playing = playing

    def set_mic_muted(self, muted):
        try:
            subprocess.run(
                ["pactl", "set-source-mute", self.mic_source, "1" if muted else "0"], check=True
            )
        except (OSError, subprocess.CalledProcessError) as e:
            rospy.logwarn(f"Could not {'mute' if muted else 'unmute'} the microphone: {e}")

    def say(self, text):
        """Make Pepper speak and block until it has finished."""
        rospy.loginfo(f"Pepper: {text}")
        self.set_mic_muted(True)
        time.sleep(0.5)
        self.pub_speech.publish(text)
        time.sleep(0.5)  # give the speakers time to start
        while self.speakers_playing:
            time.sleep(0.1)
        time.sleep(1.5)
        self.set_mic_muted(False)

    def send_goal(self, location):
        goal = PoseStamped()
        goal.header.frame_id = self.goal_frame
        goal.header.stamp = rospy.Time.now()
        goal.pose.position.x = location["x"]
        goal.pose.position.y = location["y"]
        goal.pose.orientation.z = location["z"]
        goal.pose.orientation.w = location["w"]
        rospy.loginfo(f"Going to {location['name']}")
        self.pub_goal.publish(goal)

    def questions_and_answers(self):
        self.say(self.texts["any_questions"])
        silent_turns = 0
        while silent_turns < MAX_SILENT_TURNS:
            question = listen(self.recognizer)
            if not question:
                silent_turns += 1
                continue
            silent_turns = 0
            self.say(answer_from_context(question))

    def visit_one_place(self):
        """Ask for a place and visit it. Returns False if no place was understood."""
        self.say(self.texts["which_place"])
        location = find_location(listen(self.recognizer), self.locations)
        if location is None:
            self.say(self.texts["no_place"])
            return False
        self.say(self.texts["invitation"])
        self.send_goal(location)
        time.sleep(ARRIVAL_WAIT)
        self.say(location["description"])
        self.questions_and_answers()
        return True

    def run(self):
        self.say(self.texts["presentation"])
        while not rospy.is_shutdown():
            if not self.visit_one_place():
                continue
            self.say(self.texts["another_place"])
            answer = listen(self.recognizer) or ""
            if "yes" not in answer:
                break
        self.say(self.texts["end_of_tour"])


if __name__ == "__main__":
    PepperTour().run()
