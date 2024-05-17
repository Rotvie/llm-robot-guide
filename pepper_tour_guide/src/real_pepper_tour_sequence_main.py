#!/usr/bin/env python3

import os
import json
import sys
import subprocess
import qi
import signal
import rospy
import rospkg
from std_msgs.msg import String
from geometry_msgs.msg import PoseStamped
import time

import speech_recognition as sr
r = sr.Recognizer()

import openai
from openai import OpenAI
from llama_index.core import VectorStoreIndex, SimpleDirectoryReader

openai_api_key = os.getenv('OPENAI_API_KEY')
client = OpenAI(api_key=openai_api_key)

rospack = rospkg.RosPack()
package_path = rospack.get_path('robot-tour-guide')
data_file_path = os.path.join(package_path, 'context')
config_path = os.path.join(package_path, 'config', 'config.json')

# Load speech configuration
with open(config_path, 'r') as config_file:
    config = json.load(config_file)
texts = config['texts']

# Load spacy configuration
import spacy
from spacy.matcher import PhraseMatcher
nlp = spacy.load("en_core_web_sm")
matcher = PhraseMatcher(nlp.vocab, attr="LOWER")
patterns = [nlp(text) for text in ["tables", "hall", "dorms"]]
matcher.add("LOCATION_KEYWORDS", patterns)

# Shutdown process
def signal_handler(sig, frame):
    print('Shutting down...')
    rospy.signal_shutdown('SIGINT received')
    sys.exit(0)
    
signal.signal(signal.SIGINT, signal_handler)

class Controller:
    def __init__(self, ip="tcp://192.168.1.10:9559"):
    
        rospy.init_node('controller', anonymous=True)
        self.pub_speech = rospy.Publisher("/speech", String, queue_size=10)
        self.pub_goal = rospy.Publisher('/move_base_simple/goal', PoseStamped, queue_size=10)
        self.locations = texts['locations_coordinates_description']
        self.session = qi.Session()
        self.session.connect(ip)
        
        self.boolSpeakersPlaying = True
        self.audioDevice = self.session.service("ALAudioDevice")
        self.signalID = self.audioDevice.speakersPlaying.connect(self.signalReceived)
        
    def signalReceived(self, arg):
        print(f"Speakers status changed: {'talking' if arg else 'silent'}")
        self.boolSpeakersPlaying = arg
        
    def mute_mic(self, source_name="3"):
        try:
            subprocess.run(["pactl", "set-source-mute", source_name, "1"], check=True)
            print("Microphone muted successfully.")
        except subprocess.CalledProcessError as e:
            print(f"Error muting microphone: {e}")

    def unmute_mic(self, source_name="3"):
        try:
            subprocess.run(["pactl", "set-source-mute", source_name, "0"], check=True)
            print("Microphone unmuted successfully.")
        except subprocess.CalledProcessError as e:
            print(f"Error unmuting microphone: {e}")
            
    def recognize_speech(self):
        """Recognizes speech from the microphone and returns the text."""
        with sr.Microphone() as source:
            r.adjust_for_ambient_noise(source)
            print("Listening...")
            try:
                # Adjust the timeout and phrase_time_limit as needed
                audio = r.listen(source, timeout=15, phrase_time_limit=8)
                print("Processing...")
                # Recognize speech using Google's speech recognition service
                transcript = r.recognize_google(audio)
                print(transcript)
                return transcript
            except sr.WaitTimeoutError:
                print("Listening timed out.")
                return None
            except Exception as e:
                print(f"An error occurred during speech recognition: {e}")
                return None
 
    def generate_audio(self, robot_response):
        # Publish the message for the robot to start talking
        self.mute_mic(source_name="3")
        time.sleep(0.5)
        self.pub_speech.publish(robot_response)
        
        # Initially wait a moment for the robot to start talking
        time.sleep(0.5)  # Wait a bit for the state to change to 'talking'

        # Then wait for the robot to finish talking
        while self.boolSpeakersPlaying:
            time.sleep(0.1)  # Check the flag every 100ms
            print('The robot is currently talking')
        time.sleep(1.5)
        self.unmute_mic(source_name="3")
        return
        
    def askgpt_rag(self, question):
        prompt = question
        documents = SimpleDirectoryReader(data_file_path).load_data()
        index = VectorStoreIndex.from_documents(documents)
        query_engine = index.as_query_engine()
        gpt_response = query_engine.query(prompt)
        return str(gpt_response)
        
        
    def q_and_a(self):
        self.generate_audio(texts['any_questions'])
        count = 0
        # Loop continuously until a certain condition is met
        while True:
            transcript = self.recognize_speech()
            if transcript:
                answer = self.askgpt_rag(transcript)
                if answer:
                    self.generate_audio(answer)
            else:
                # Handling when no speech is recognized or an error occurs
                count += 1
                if count == 2:
                    print("Maximum retries reached or no input detected.")
                    break
        
    def presentation(self):
        self.generate_audio(texts['presentation'])
        
    def choose_destination(self):
        self.generate_audio(texts['which_place'])
        #user_input = input("Please enter the place you want to visit (library, hall, dorms): ").lower()
        user_input = self.recognize_speech().lower()

        doc = nlp(user_input)
        matches = matcher(doc)

        destination = None  # Initialize destination to None
        for match_id, start, end in matches:
            span = doc[start:end]  # The matched span
            destination = span.text

        if destination:  # Proceed only if destination is not None
            for location in self.locations:
                if location['name'] == destination:
                    self.send_goal(location['x'], location['y'], location['z'], location['w'])
                    time.sleep(2) # Change this later
                    self.generate_audio(location['description'])
                    self.q_and_a()
                    return True  # Indicate a valid location was selected and processed
        else:  # If the destination is not found or not set
            self.generate_audio(texts['no_place'])
            return False  # Indicate no valid location was found     
            
    def send_goal(self, x, y, z, w):
        goal = PoseStamped()
        goal.header.frame_id = "base_footprint"
        goal.header.stamp = rospy.Time.now()
        goal.pose.position.x = x
        goal.pose.position.y = y
        goal.pose.orientation.z = z
        goal.pose.orientation.w = w

        # Log the goal being sent
        rospy.loginfo('Sending goal: x=%f, y=%f, z=%f, w=%f' % (x, y, z, w))
            
        # Publish the goal
        self.pub_goal.publish(goal)
        
    def tour_single(self):
        self.presentation()       
        while True:  # Keep asking for destinations until the loop is explicitly broken
            destination_chosen = self.choose_destination()
            if destination_chosen:
                self.generate_audio(texts['another_place'])
                #again = input(texts['another_place']).lower()
                again = self.recognize_speech().lower()
                if again != "yes":
                    self.generate_audio(texts['end_of_tour'])
                    break  # Exit the loop if the user doesn't want to continue
            # No else block needed here; if choose_destination returns False, it will loop back and ask again.
        print("Tour is over")
            
if __name__ == '__main__':
    try:
        robot = Controller()
        time.sleep(1) # Wait for node to initialize correctly
        robot.tour_single()
        rospy.spin()
    except rospy.ROSInterruptException:
        pass

