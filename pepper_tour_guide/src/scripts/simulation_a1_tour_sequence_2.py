#!/usr/bin/env python3

import os
import json
import signal
import sys
import threading
import time
import logging
from playsound import playsound
from openai import OpenAI
import speech_recognition as sr
from llama_index.core import VectorStoreIndex, SimpleDirectoryReader

import rospy
import rospkg
from actionlib import SimpleActionClient
from move_base_msgs.msg import MoveBaseAction, MoveBaseGoal

import warnings
warnings.filterwarnings("ignore", category=DeprecationWarning)

def signal_handler(sig, frame):
    print('Shutting down...')
    rospy.signal_shutdown('SIGINT received')
    sys.exit(0)
    
signal.signal(signal.SIGINT, signal_handler)


def setup_logger(name, log_file, level=logging.INFO):
        logger = logging.getLogger(name)
        logger.setLevel(level)

        formatter = logging.Formatter('%(asctime)s | %(levelname)s | %(message)s', '%Y-%m-%d %H:%M:%S')

        file_handler = logging.FileHandler(log_file)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(formatter)
        logger.addHandler(stream_handler)

        return logger

###START OF CONFIG### 
openai_api_key = os.getenv('OPENAI_API_KEY')
client = OpenAI(api_key=openai_api_key)

rospack = rospkg.RosPack()
package_path = rospack.get_path('robot-tour-guide')
speech_file_path = os.path.join(package_path, 'assets', 'speech.mp3')
beep_file_path = os.path.join(package_path, 'assets', 'beep.mp3')
data_file_path = os.path.join(package_path, 'context')
log_file_path = os.path.join(package_path, 'assets', 'process.log')
log = setup_logger('pythonConfig', log_file_path, logging.DEBUG)


audio_enabled = True

invitation = "Please follow me to our next stop!"

any_questions = "I am ready to answer any questions you have!"

last_question = "Any final questions before we proceed to our next stop?"

presentation = "Welcome, ladies and gentlemen! I am A1, your robotic companion and guide for today's journey through Cardiff University. It will be my absolute pleasure to introduce you to the various notable spots around our esteemed campus. Let's make our way, shall we?"

end_of_tour = "As we conclude our journey around Cardiff University, I want to extend my heartfelt thanks to each and every one of you for joining me today. It has been an absolute delight to share the wonders of our campus with such a wonderful audience. Remember, this is not a goodbye, but a see-you-later, as we hope to welcome you back to our academic community soon. Safe travels and take care until we meet again!"

locations_coordinates_description_deprecated = """
[
    {
        "name": "library", "x": 2.0, "y": 2.0, "z": 0.0, "w": 1.0,
        "description": "Behold the grand library, the intellectual heart of our university, where knowledge spans the ages and wisdom resides in every tome."
    },
    {
        "name": "hall", "x": -3.0, "y": 3.0, "z": 0.0, "w": 1.0, 
        "description": "This magnificent hall stands as the vibrant epicenter of our university."
    },
    {
        "name": "dorms", "x": -4.0, "y": -4.0, "z": 0.0, "w": 1.0, 
        "description": "These are the dormitories, our university's cosy sanctuaries, where students find respite and camaraderie after a day's scholarly pursuits."
    }
]
"""

locations_coordinates_description = """
[
    {
        "name": "library", "x": 2.0, "y": 2.0, "z": 0.0, "w": 1.0,
        "description": "Behold the grand library, the intellectual heart of our university, where knowledge spans the ages and wisdom resides in every tome."
    },
    {
        "name": "hall", "x": -3.0, "y": 3.0, "z": 0.0, "w": 1.0, 
        "description": "This magnificent hall stands as the vibrant epicenter of our university, hosting events that weave the fabric of our community."
    }
]
"""

###END OF CONFIG###

class Controller:
    def __init__(self):
        rospy.init_node('controller', anonymous=True)
        self.action_client = SimpleActionClient('move_base', MoveBaseAction)
        self.locations = json.loads(locations_coordinates_description)
        self.log_message(log, 'debug', 'Controller Initialized. Starting the tour.') 
            
    def send_goal(self, x, y, z, w):
        goal = MoveBaseGoal()
        goal.target_pose.header.frame_id = "map"
        goal.target_pose.header.stamp = rospy.Time.now()
        goal.target_pose.pose.position.x = x
        goal.target_pose.pose.position.y = y
        goal.target_pose.pose.orientation.z = z
        goal.target_pose.pose.orientation.w = w

        self.log_message(log, 'debug', 'Sending goal: x=%f, y=%f, z=%f, w=%f' % (x, y, z, w))
        
        self.generate_audio(invitation, audio_enabled)
            
        self.action_client.wait_for_server()
        self.action_client.send_goal(goal)
        self.action_client.wait_for_result()
        
    def generate_audio(self, robot_response, audio_enabled):
        if audio_enabled: 
            response = client.audio.speech.create(
            model="tts-1",
            voice="echo",
            input=robot_response)
                                                                       
            response.stream_to_file(speech_file_path)
            playsound(speech_file_path)
        else: 
            self.log_message(log, 'debug', 'The audio is not enabled')

    def presentation(self):
        self.generate_audio(presentation, audio_enabled)        
        self.log_message(log, 'debug', 'Presentation completed.')
        
    def tour_sequence(self):
        self.presentation()
        for location in self.locations:
            self.send_goal(location['x'], location['y'], location['z'], location['w'])
            self.log_message(log, 'debug', 'Arrived at ' + location['name'] + '. ' + location['description'])
            self.generate_audio(location['description'], audio_enabled)
            self.q_and_a()
            time.sleep(3)  
        self.generate_audio(end_of_tour, audio_enabled)
    
    def askgpt_rag(self, question):
        prompt = question
        documents = SimpleDirectoryReader(data_file_path).load_data()
        index = VectorStoreIndex.from_documents(documents)
        query_engine = index.as_query_engine()
        gpt_response = query_engine.query(prompt)
        return str(gpt_response)
     
    def q_and_a(self):
        r = sr.Recognizer()
        no_input_count = 0  # Counter for no input instances

        while True:  # Keep asking until break condition is met
            with sr.Microphone() as source:
                if no_input_count == 0:
                    self.log_message(log, 'info', any_questions)
                    self.generate_audio(any_questions, audio_enabled)  


                else:
                    self.log_message(log, 'info', last_question)
                    self.generate_audio(last_question, audio_enabled)  

                r.adjust_for_ambient_noise(source, duration=0.5)
                try:
                    playsound(beep_file_path)
                    #time.sleep(1)
                    self.log_message(log, 'debug', 'Listening started...')
                    audio_data = r.listen(source, phrase_time_limit=10)
                    self.log_message(log, 'debug', 'Recognizing speech...')
                    question = r.recognize_google(audio_data)
                    self.log_message(log, 'info', f"Question: {question}")

                    answer = self.askgpt_rag(question)
                    if answer:  
                        self.log_message(log, 'info', f"Answer: {answer}")
                        self.generate_audio(answer, audio_enabled)  
                    no_input_count = 0  
                except sr.UnknownValueError:
                    self.log_message(log, 'debug', "No question detected.")
                    no_input_count += 1
                except sr.RequestError as e:
                    self.log_message(log, 'error', f"Could not request results from Google Speech Recognition service; {e}")
                    return

                if no_input_count >= 2:  # Break the loop after giving a last chance
                    self.log_message(log, 'debug', "Moving to the next location.")
                    break
        return            
            
    def log_message(self, log, level, message):

        if level.lower() == 'debug':
            log.debug(message)
        elif level.lower() == 'info':
            log.info(message)
        elif level.lower() == 'warning':
            log.warning(message)
        elif level.lower() == 'error':
            log.error(message)
        elif level.lower() == 'critical':
            log.critical(message)
        else:
            raise ValueError(f"Unknown log level: {level}")


if __name__ == '__main__':
    try:
        robot = Controller()
        robot.tour_sequence()
        rospy.spin()
    except rospy.ROSInterruptException:
        pass
        
