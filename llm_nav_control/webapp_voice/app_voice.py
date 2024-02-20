#!/usr/bin/env python3

import os
import signal
import sys
import json
import time
import datetime
import threading
import pyttsx3  
import subprocess
from flask import Flask, request, send_from_directory, jsonify, render_template
from flask_restful import Resource, Api
from flask_cors import CORS

import openai
from openai import OpenAI
client = OpenAI()

import rospy
import rospkg
rospack = rospkg.RosPack()
from std_msgs.msg import String

rospack = rospkg.RosPack()
package_path = rospack.get_path('llm-robot-control')
log_file_path = os.path.join(package_path, 'log', 'history.txt')

def signal_handler(sig, frame):
    print('Shutting down...')
    rospy.signal_shutdown('SIGINT received')
    sys.exit(0)
    
signal.signal(signal.SIGINT, signal_handler)

app = Flask(__name__)
CORS(app)
api = Api(app)

openai_api_key = os.getenv('OPENAI_API_KEY')
spin_lock = threading.Lock()
tts_engine = pyttsx3.init()
tts_lock = threading.Lock()

def speak(text):
    with tts_lock:
        tts_engine.say(text)
        tts_engine.runAndWait()

class ROSGPTNode():
    def __init__(self):
        self.node_name = 'gpt_node'
        rospy.init_node(self.node_name, anonymous=True)
        self.publisher = rospy.Publisher('/voice_cmd', String, queue_size=10)

    def publish_message(self, message):
        msg = String()
        msg.data = message
        self.publisher.publish(msg)

def process_and_publish_chatgpt_response(chatgpt_ros_node, text_command, chatgpt_response):
    chatgpt_ros_node.publish_message(chatgpt_response)
    with spin_lock:
        rospy.spin()  
        

class ROSGPTProxy(Resource):

    def __init__(self, gpt_node):

        self.gpt_node = gpt_node

    def askGPT(self, text_command):

        prompt = '''Consider the following ontology:
                    {"action": "go_to_goal", "params": {"location": {"type": "str", "value": location}}, "schedule": schedule}
                    {"action": "move", "params": {"distance": distance, "is_forward": is_forward}, "schedule": schedule}
                    {"action": "rotate", "params": {"angle": angle, "is_clockwise": is_clockwise}, "schedule": schedule}
                    {"action": "status", "params": {"is_battery": is_battery, "is_pose": is_pose, "is_time": is_time, "is_ongoing": is_ongoing}}
                    {"action": "interrupt", "params": {"is_interrupt": is_interrupt}, "schedule": schedule}

                    You will be given human language prompts, and you need to return a JSON conformant to the ontology. Any action not in the ontology must be ignored. Here are some examples.

                    prompt: "Move forward for 1 meter."
                    returns: {"action": "move", "params": {"distance": 1, "is_forward": true}, "schedule": 0}

                    prompt: "Rotate 60 degree in clockwise direction and make pizza."
                    returns: {"action": "rotate", "params": {"angle": 60, "is_clockwise": true}, "schedule": 0}
                    
                    prompt: "Go to the bedroom and sleep."
                    returns: {"action": "go_to_goal", "params": {"location": {"type": "str", "value": "bedroom"}}, "schedule": 0}
                    
                    prompt: "Hey, what time is it?"
                    returns: {"action": "status", "params": {"is_battery": false, "is_pose": false, "is_time": true, "is_ongoing": false}}
                    
                    prompt: "Where are you?"
                    returns: {"action": "status", "params": {"is_battery": false, "is_pose": true, "is_time": false, "is_ongoing": false}}
                    
                    prompt: "What are you doing now?"
                    returns: {"action": "status", "params": {"is_battery": false, "is_pose": false, "is_time": false, "is_ongoing": true}}
                    
                    prompt: "Stop what you're doing in 30 seconds."
                    returns: {"action": "interrupt", "params": {"is_interrupt": true}, "schedule": 30}
                    
                    prompt: "Stop right there"
                    returns: {"action": "interrupt", "params": {"is_interrupt": true}, "schedule": 0}
                    
                    prompt: "Go to the lamp in 20 seconds."
                    returns: {"action": "go_to_goal", "params": {"location": {"type": "str", "value": "lamp"}}, "schedule": 20}'''
                    
        prompt = prompt+'\nprompt: '+text_command

        messages = [
            {"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": prompt}
        ]

        try:
            response = client.chat.completions.create(model="gpt-3.5-turbo",
            messages=messages)
        except openai.InvalidRequestError as e:
            print(f"Error: {e}")
            return None
        except Exception as e:
            print(f"Unexpected error: {e}")
            return None
        
        # Extract the GPT-3 model response from the returned JSON
        chatgpt_response = response.choices[0].message.content.strip()
        #print(chatgpt_response)
        # Find the start and end indices of the JSON string in the response
        start_index = chatgpt_response.find('{')
        end_index = chatgpt_response.rfind('}') + 1
        # Extract the JSON string from the response
        json_response_dict = chatgpt_response[start_index:end_index]
        #print('\n\n\njson_response_dict ',json_response_dict)
        return json.dumps({'text': chatgpt_response, 'json': json_response_dict})



    def post(self):

        #text_command = request.form['text_command']
        text_command = request.json.get('text_command')
        self.log_request(text_command)
        
        print('[API] Command received: ', text_command, '. Processing your request.')
        # Run the speak function on a separate thread
        #print('text_command:', text_command,'\n')
        #threading.Thread(target=speak, args=(text_command+"Message received. Now consulting LLM for a response.",)).start()
        chatgpt_response = self.askGPT(text_command)
        print ('[API] Response received from LLM. \n', str(json.loads(chatgpt_response))[:200], '...')
        #print('eval(chatgpt_response)', eval(chatgpt_response))
        #Run the speak function on a separate thread
        #threading.Thread(target=speak, args=("We have received a response from LLM.",)).start()

        if chatgpt_response is None:
            return {'error': 'An error occurred while processing the request'}

        threading.Thread(target=process_and_publish_chatgpt_response, args=(self.gpt_node, text_command, chatgpt_response)).start()
        
        #This is a test for the Test branch 
        return json.loads(chatgpt_response)
        
    def log_request(self, request):
        log_entry = {
            'timestamp': time.time(),
            'request': request
        }

        log_entry_str = json.dumps(log_entry)
        os.makedirs(os.path.dirname(log_file_path), exist_ok=True)
        with open(log_file_path, 'a') as file:
            file.write('[USER]-'+log_entry_str + '\n')  


@app.route('/')
def index():

    #return send_from_directory(os.path.join(rospack.get_path('llm-robot-control'), 'webapp'), 'index.html')
    return render_template('index.html')
    
    
def main():
    chatgpt_ros_node = ROSGPTNode()
    api.add_resource(ROSGPTProxy, '/llm-robot-control', resource_class_args=(chatgpt_ros_node,))
    app.run(debug=True, host='0.0.0.0', port=5000)

if __name__ == '__main__':
    main()

