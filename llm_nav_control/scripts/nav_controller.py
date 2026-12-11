#!/usr/bin/env python3

import os
import json
import math
import threading
import datetime
import time
import random
from termcolor import colored
from collections import deque
from queue import PriorityQueue
import rospy
import rospkg
import tf
from tf.transformations import quaternion_from_euler
from std_msgs.msg import String
from geometry_msgs.msg import Twist, PoseWithCovarianceStamped
from actionlib import SimpleActionClient
from actionlib_msgs.msg import GoalStatus
from move_base_msgs.msg import MoveBaseAction, MoveBaseGoal

from playsound import playsound
from pathlib import Path
from openai import OpenAI

rospack = rospkg.RosPack()
package_path = rospack.get_path('llm-robot-control')
log_file_path = os.path.join(package_path, 'log', 'history.txt')

audio=True
openai_api_key = os.getenv('OPENAI_API_KEY')
client = OpenAI(api_key=openai_api_key)
speech_file_path = os.path.join(package_path, 'log', 'speech.mp3')

locations_json = """
[
    {"name": "chair", "x": 3.0, "y": 3.0, "z": 0.0, "w": 1.0},
    {"name": "big table", "x": -3.0, "y": 3.0, "z": 0.0, "w": 1.0},
    {"name": "lamp", "x": -4.0, "y": -4.0, "z": 0.0, "w": 1.0}
]
"""

locations = json.loads(locations_json)

class Controller:
    def __init__(self):
        rospy.init_node('controller', anonymous=True)

        self.pose_subscriber = rospy.Subscriber('/amcl_pose', PoseWithCovarianceStamped, self.pose_callback)
        self.voice_cmd_subscriber = rospy.Subscriber('/voice_cmd', String, self.voice_cmd_callback)
        self.action_client = SimpleActionClient('move_base', MoveBaseAction)
        self.action_log = deque(maxlen=100)
        self.busy_condition = threading.Condition()
        self.is_busy = False

        self.x = 0.0
        self.y = 0.0
        self.theta = 0.0

        self.action_queue = PriorityQueue()
        self.worker_thread = threading.Thread(target=self.process_action_queue)
        self.worker_thread.daemon = True
        self.worker_thread.start()

        rospy.loginfo('Controller Initialized. Waiting for commands.')

    def voice_cmd_callback(self, msg):
        try:
            wrapper = json.loads(msg.data)
            cmd = json.loads(wrapper["json"])

            rospy.loginfo(f'Received command: {cmd}')

            action = cmd.get("action")
            delay = cmd.get("schedule", 0)  
            execution_time = time.time() + delay  

            self.action_queue.put((execution_time, cmd))
            rospy.loginfo(f"Queue contents: {[item[1] for item in self.action_queue.queue]}")

        except json.JSONDecodeError:
            rospy.logerr('Invalid JSON command received.')
            self.log_action('fail', "Invalid JSON command received", None)   
        except Exception as e:
            rospy.logerr(f'Error processing command: {e}')
            self.log_action('fail', "Error processing command: {e}", None)   

    def process_action_queue(self):
        while not rospy.is_shutdown():
            current_time = time.time()
            if not self.action_queue.empty():
                next_execution_time, cmd = self.action_queue.queue[0]  # Peek at the next item
                if current_time >= next_execution_time:
                        if not self.is_busy or cmd.get("action") in ["status", "interrupt"]:
                            _, cmd = self.action_queue.get()  # Get the highest priority item
                            current_action = cmd.get("action")
                            current_params = cmd.get("params", {})
                            action_executed = self.schedule_action(current_action, current_params)

                            if action_executed:
                                self.action_queue.task_done()
                                rospy.loginfo(f"Action executed and removed from queue: {cmd}.")
                            else:
                                # This block should be unreachable for "status" and "interrupt" actions
                                rospy.loginfo(f"Failed to execute action immediately: {cmd}")
                                self.log_action('fail', f"Failed at executing {current_action}", current_params)   
                        else:
                            # Wait for the robot to become available for non-immediate actions
                            robot_response = "I'm currently busy. I'll execute your goal once I'm available again."
                            rospy.loginfo(colored(robot_response, 'green'))
                            if audio: 
                                self.generate_audio(robot_response)
                            self.wait_for_robot()
                            # Try to execute the action again
                            _, cmd = self.action_queue.get()  # We need to get the command again as the situation might have changed
                            action_executed = self.schedule_action(cmd.get("action"), cmd.get("params", {}))
                            if action_executed:
                                self.action_queue.task_done()
                                rospy.loginfo(f"Action executed after waiting: {cmd}.")
                            else:
                                rospy.loginfo(f"Re-attempting execution failed: {cmd}")
                                self.log_action('fail', f"Failed at executing {current_action}", current_params)   
                else:
                    time.sleep(0.1)  # Sleep if it's not yet time for the next action
            else:
                time.sleep(0.1)  # Sleep if the queue is empty
                
    def wait_for_robot(self):
        """Wait for the robot to become available."""
        with self.busy_condition:
            self.busy_condition.wait_for(lambda: not self.is_busy)  # Use lambda for condition

    def schedule_action(self, action, params):
        if action == "status":
            self.handle_status(params)
            return True
        elif action == "interrupt":
            self.handle_interrupt(params)
            return True

        rospy.loginfo(f"Current busy state: {self.is_busy}")

        if self.is_busy:
            rospy.loginfo("Robot is currently busy. Please wait until the current goal is completed.")
            return False

        elif action == "go_to_goal":
            rospy.loginfo(f"Starting the {action} action")
            return self.handle_go_to_goal(params)
        elif action == "move":
            rospy.loginfo(f"Starting the {action} action")
            return self.handle_displace(params)
        elif action == "rotate":
            rospy.loginfo(f"Starting the {action} action")
            return self.handle_rotate(params)

        return False  # Fallback case, should not reach here

    def goal_done_cb(self, state, result):
        if state == GoalStatus.SUCCEEDED:
            rospy.loginfo("Goal achieved successfully.")
            self.is_busy = False
        else:
            rospy.logwarn(f"Goal completed with state: {state}")    
        with self.busy_condition:
            self.busy_condition.notify_all()                

    def send_goal(self, x, y, z, w):
        if self.is_busy:
            rospy.loginfo("Robot is currently busy. Please wait until the current goal is completed.")
            return  False

        self.is_busy = True
        goal = MoveBaseGoal()
        goal.target_pose.header.frame_id = "map"
        goal.target_pose.header.stamp = rospy.Time.now()
        goal.target_pose.pose.position.x = x
        goal.target_pose.pose.position.y = y
        goal.target_pose.pose.orientation.z = z
        goal.target_pose.pose.orientation.w = w

        robot_response = "Sure! I'll start executing the goal."
        rospy.loginfo('Sending goal: x=%f, y=%f, z=%f, w=%f' % (x, y, z, w))
        if audio: 
            self.generate_audio(robot_response)
        self.action_client.wait_for_server()
        self.action_client.send_goal(goal, done_cb=self.goal_done_cb)
        return True

    def handle_go_to_goal(self, params):
        location_name = params.get('location', {}).get('value', '').lower()
        for location in locations:
            if location["name"].lower() == location_name:
                result = self.send_goal(location["x"], location["y"], location["z"], location["w"])
                break
        else:
            robot_response = "I'm sorry, I can't find the location. Please try again."
            rospy.loginfo(colored(robot_response, 'green'))
            if audio: 
                self.generate_audio(robot_response)
            return False
        self.log_action('go_to_goal', f"Moving to the {location_name}", params)   
        return result

    def handle_displace(self, params):
        distance = params.get("distance", 1.0)
        is_forward = params.get("is_forward", True)
        goal_x = self.x + (distance * math.cos(self.theta)) * (1 if is_forward else -1)
        goal_y = self.y + (distance * math.sin(self.theta)) * (1 if is_forward else -1)
        orientation_q = quaternion_from_euler(0, 0, self.theta)
        result = self.send_goal(goal_x, goal_y, orientation_q[2], orientation_q[3])
        self.log_action('move', f"Moving {distance} meters", params)   
        return result

    def handle_rotate(self, params):
        angle_degrees = params.get("angle", 180.0)
        is_clockwise = params.get("is_clockwise", True)
        angle_radians = math.radians(angle_degrees) * (-1 if is_clockwise else 1)
        new_orientation_q = tf.transformations.quaternion_multiply(
            quaternion_from_euler(0, 0, self.theta),
            quaternion_from_euler(0, 0, angle_radians)
        )
        result = self.send_goal(self.x, self.y, new_orientation_q[2], new_orientation_q[3])
        self.log_action('rotate', f"Rotating {angle_degrees} degrees", params)   
        return result

    def handle_status(self, params):
        is_battery = params.get("is_battery", False)
        is_pose = params.get("is_pose", False)
        is_time = params.get("is_time", False)
        is_ongoing = params.get("is_ongoing", False)

        if is_battery:
            battery_level = random.randint(0, 100)  
            robot_response = f"My current battery level is {battery_level}%."
            rospy.loginfo(colored(robot_response, 'green'))
            if audio: 
                self.generate_audio(robot_response)

        if is_pose:
            robot_response = f"I'm currently in coordinates {self.x:.3f}, {self.y:.3f} with a {self.theta:.3f} angle from the origin."
            rospy.loginfo(colored(robot_response, 'green'))
            if audio: 
                self.generate_audio(robot_response)

        if is_time:
            current_time = datetime.datetime.now().strftime("%H:%M:%S")
            robot_response = f"The current time is {current_time}."
            rospy.loginfo(colored(robot_response, 'green'))
            if audio: 
                self.generate_audio(robot_response)

        if is_ongoing: 
            if self.action_log:
                last_action = self.action_log[-1] 
                time_since_action = time.time() - last_action['timestamp']
                minutes_ago = int(time_since_action // 60)
                seconds_ago = int(time_since_action % 60)

                if minutes_ago > 0:
                    time_ago_str = f"{minutes_ago} minutes and {seconds_ago} seconds ago"
                else:
                    time_ago_str = f"{seconds_ago} seconds ago"

                action_description = last_action['description']
                robot_response = f"The last thing I did was {action_description}. That was {time_ago_str}."
                print(robot_response)
                rospy.loginfo(colored(robot_response, 'green'))
                if audio: 
                    self.generate_audio(robot_response)
                
            else:
                robot_response = "I haven't performed any actions recently."
                rospy.loginfo(colored(robot_response, 'green'))
                if audio: 
                    self.generate_audio(robot_response)
                
        self.log_action('status', "Returning my status", params)   
        return True

    def handle_interrupt(self, params):
        is_interrupt = params.get("is_interrupt", False)

        if is_interrupt:
            robot_response = "Understood! I'm canceling all actions."
            rospy.loginfo(colored(robot_response,'green'))
            if audio: 
                self.generate_audio(robot_response)

            self.action_client.cancel_all_goals()

            while not self.action_queue.empty():
                try:
                    self.action_queue.get_nowait()
                except Queue.Empty:
                    break  
            self.is_busy = False  
        self.log_action('interrupt', "Interrupting the current action", params)   
        return True

    def pose_callback(self, msg):
        position = msg.pose.pose.position
        orientation = msg.pose.pose.orientation
        self.x, self.y = position.x, position.y
        euler = tf.transformations.euler_from_quaternion([orientation.x, orientation.y, orientation.z, orientation.w])
        self.theta = euler[2]

    def log_action(self, action_type, description, params=None):
        log_entry = {
            'timestamp': time.time(),
            'action_type': action_type,
            'description': description,
            'params': params or {}
        }
        self.action_log.append(log_entry)
        log_entry_str = json.dumps(log_entry)
        os.makedirs(os.path.dirname(log_file_path), exist_ok=True)
        with open(log_file_path, 'a') as file:
            file.write('[ROBOT]-'+log_entry_str + '\n')  

    def get_log_entries(self, since_time=None, action_type=None):
        results = []
        for entry in self.action_log:
            if since_time and entry['timestamp'] < since_time:
                continue
            if action_type and entry['action_type'] != action_type:
                continue
            results.append(entry)
        return results
        
    def generate_audio(self, robot_response):

        response = client.audio.speech.create(
        model="tts-1",
        voice="alloy",
        input=robot_response)
                                                                       
        response.stream_to_file(speech_file_path)
        playsound(speech_file_path)

if __name__ == '__main__':
    try:
        Controller()
        rospy.spin()
    except rospy.ROSInterruptException:
        pass

