#!/usr/bin/env python3
"""Scripted tour for a simulated robot (the Unitree A1 in Gazebo).

The robot visits every configured place in order through move_base,
describes it, and answers questions from the context folder. Speech is
synthesised with OpenAI TTS and played on the host.
"""

import os
import time

import rospkg
import rospy
import speech_recognition as sr
from actionlib import SimpleActionClient
from move_base_msgs.msg import MoveBaseAction, MoveBaseGoal
from openai import OpenAI
from playsound import playsound

from tour_common import answer_from_context, listen

PACKAGE_PATH = rospkg.RosPack().get_path("pepper_tour_guide")
BEEP_FILE = os.path.join(PACKAGE_PATH, "assets", "beep.mp3")
SPEECH_FILE = os.path.expanduser("~/.ros/pepper_tour_guide/speech.mp3")
MAX_SILENT_TURNS = 2


class SimTour:
    def __init__(self):
        rospy.init_node("sim_tour")
        self.texts = rospy.get_param("~texts")
        self.locations = rospy.get_param("~locations")
        self.speak_enabled = rospy.get_param("~speak", True)
        self.tts_voice = rospy.get_param("~tts_voice", "echo")
        self.client = OpenAI() if self.speak_enabled else None
        self.recognizer = sr.Recognizer()
        self.action_client = SimpleActionClient("move_base", MoveBaseAction)

    def say(self, text):
        rospy.loginfo(f"Robot: {text}")
        if not self.speak_enabled:
            return
        response = self.client.audio.speech.create(model="tts-1", voice=self.tts_voice, input=text)
        os.makedirs(os.path.dirname(SPEECH_FILE), exist_ok=True)
        response.stream_to_file(SPEECH_FILE)
        playsound(SPEECH_FILE)

    def go_to(self, location):
        goal = MoveBaseGoal()
        goal.target_pose.header.frame_id = "map"
        goal.target_pose.header.stamp = rospy.Time.now()
        goal.target_pose.pose.position.x = location["x"]
        goal.target_pose.pose.position.y = location["y"]
        goal.target_pose.pose.orientation.z = location["z"]
        goal.target_pose.pose.orientation.w = location["w"]
        rospy.loginfo(f"Going to {location['name']}")
        self.say(self.texts["invitation"])
        self.action_client.wait_for_server()
        self.action_client.send_goal(goal)
        self.action_client.wait_for_result()

    def questions_and_answers(self):
        silent_turns = 0
        while silent_turns < MAX_SILENT_TURNS:
            self.say(self.texts["any_questions"] if silent_turns == 0 else self.texts["last_question"])
            playsound(BEEP_FILE)  # tell visitors the robot is listening
            question = listen(self.recognizer, phrase_time_limit=10)
            if not question:
                silent_turns += 1
                continue
            silent_turns = 0
            self.say(answer_from_context(question))

    def run(self):
        self.say(self.texts["presentation"])
        for location in self.locations:
            if rospy.is_shutdown():
                return
            self.go_to(location)
            self.say(location["description"])
            self.questions_and_answers()
            time.sleep(3)
        self.say(self.texts["end_of_tour"])


if __name__ == "__main__":
    SimTour().run()
