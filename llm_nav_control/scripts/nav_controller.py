#!/usr/bin/env python3
"""Execute the JSON actions published on /voice_cmd.

Actions are queued by their scheduled time. Motion actions (go_to_goal,
move, rotate) become move_base goals and wait while the robot is busy;
status and interrupt run at once. Replies are spoken with OpenAI TTS.
"""

import datetime
import itertools
import json
import math
import os
import random
import threading
import time
from collections import deque

import rospy
import tf.transformations as tft
from actionlib import SimpleActionClient
from geometry_msgs.msg import PoseWithCovarianceStamped
from move_base_msgs.msg import MoveBaseAction, MoveBaseGoal
from openai import OpenAI
from playsound import playsound
from std_msgs.msg import String

IMMEDIATE_ACTIONS = ("status", "interrupt")


class NavController:
    def __init__(self):
        rospy.init_node("nav_controller")
        self.locations = {loc["name"].lower(): loc for loc in rospy.get_param("~locations", [])}
        self.speak_enabled = rospy.get_param("~speak", True)
        self.tts_voice = rospy.get_param("~tts_voice", "alloy")
        self.history_file = os.path.expanduser(
            rospy.get_param("~history_file", "~/.ros/llm_nav_control/history.log")
        )
        self.speech_file = os.path.join(os.path.dirname(self.history_file), "speech.mp3")
        self.client = OpenAI() if self.speak_enabled else None

        self.x = self.y = self.theta = 0.0
        self.is_busy = False
        self.action_log = deque(maxlen=100)
        self.pending = []  # (due time, arrival order, command)
        self.pending_lock = threading.Lock()
        self.order = itertools.count()  # tie-breaker so equal times never compare dicts

        self.action_client = SimpleActionClient("move_base", MoveBaseAction)
        rospy.Subscriber("/amcl_pose", PoseWithCovarianceStamped, self.pose_callback)
        rospy.Subscriber("/voice_cmd", String, self.command_callback)
        threading.Thread(target=self.process_queue, daemon=True).start()
        rospy.loginfo(f"Ready. Known locations: {', '.join(self.locations) or 'none'}")

    # --- input -----------------------------------------------------------

    def command_callback(self, msg):
        try:
            cmd = json.loads(msg.data)
        except json.JSONDecodeError:
            rospy.logerr("Invalid JSON command received.")
            self.log_action("fail", "Invalid JSON command received")
            return
        due = time.time() + cmd.get("schedule", 0)
        with self.pending_lock:
            self.pending.append((due, next(self.order), cmd))
        rospy.loginfo(f"Queued: {cmd}")

    def pose_callback(self, msg):
        p, q = msg.pose.pose.position, msg.pose.pose.orientation
        self.x, self.y = p.x, p.y
        self.theta = tft.euler_from_quaternion([q.x, q.y, q.z, q.w])[2]

    # --- queue -----------------------------------------------------------

    def process_queue(self):
        announced = set()
        while not rospy.is_shutdown():
            cmd, waiting = self.next_runnable()
            if cmd is not None:
                self.execute(cmd.get("action"), cmd.get("params", {}))
                continue
            for order in waiting - announced:
                self.say("I'm currently busy. I'll execute your goal once I'm available again.")
            announced = waiting
            time.sleep(0.1)

    def next_runnable(self):
        """Pop the earliest due command that can run now.

        Status and interrupt always can; motion only when the robot is free.
        Returns (command or None, arrival orders of due motions left waiting).
        """
        now = time.time()
        with self.pending_lock:
            for item in sorted(i for i in self.pending if i[0] <= now):
                if item[2].get("action") in IMMEDIATE_ACTIONS or not self.is_busy:
                    self.pending.remove(item)
                    return item[2], set()
            return None, {i[1] for i in self.pending if i[0] <= now}

    def execute(self, action, params):
        handlers = {
            "go_to_goal": self.handle_go_to_goal,
            "move": self.handle_move,
            "rotate": self.handle_rotate,
            "status": self.handle_status,
            "interrupt": self.handle_interrupt,
        }
        handler = handlers.get(action)
        if handler is None:
            rospy.logwarn(f"Unknown action: {action}")
            self.log_action("fail", f"Unknown action {action}", params)
            return
        rospy.loginfo(f"Executing {action}: {params}")
        handler(params)

    # --- motion ----------------------------------------------------------

    def send_goal(self, x, y, qz, qw):
        self.is_busy = True
        goal = MoveBaseGoal()
        goal.target_pose.header.frame_id = "map"
        goal.target_pose.header.stamp = rospy.Time.now()
        goal.target_pose.pose.position.x = x
        goal.target_pose.pose.position.y = y
        goal.target_pose.pose.orientation.z = qz
        goal.target_pose.pose.orientation.w = qw
        rospy.loginfo(f"Sending goal: x={x:.2f}, y={y:.2f}, qz={qz:.2f}, qw={qw:.2f}")
        self.say("Sure! I'll start executing the goal.")
        self.action_client.wait_for_server()
        self.action_client.send_goal(goal, done_cb=self.goal_done)

    def goal_done(self, state, result):
        rospy.loginfo(f"Goal finished with state {state}.")
        self.is_busy = False  # free the robot whether the goal succeeded or not

    def handle_go_to_goal(self, params):
        name = params.get("location", {}).get("value", "").lower()
        loc = self.locations.get(name)
        if loc is None:
            self.say("I'm sorry, I can't find the location. Please try again.")
            self.log_action("fail", f"Unknown location {name}", params)
            return
        self.send_goal(loc["x"], loc["y"], loc["z"], loc["w"])
        self.log_action("go_to_goal", f"moving to the {name}", params)

    def handle_move(self, params):
        distance = params.get("distance", 1.0)
        sign = 1 if params.get("is_forward", True) else -1
        x = self.x + sign * distance * math.cos(self.theta)
        y = self.y + sign * distance * math.sin(self.theta)
        q = tft.quaternion_from_euler(0, 0, self.theta)
        self.send_goal(x, y, q[2], q[3])
        self.log_action("move", f"moving {distance} meters", params)

    def handle_rotate(self, params):
        angle = params.get("angle", 180.0)
        sign = -1 if params.get("is_clockwise", True) else 1
        q = tft.quaternion_from_euler(0, 0, self.theta + sign * math.radians(angle))
        self.send_goal(self.x, self.y, q[2], q[3])
        self.log_action("rotate", f"rotating {angle} degrees", params)

    # --- immediate -------------------------------------------------------

    def handle_status(self, params):
        if params.get("is_battery"):
            # The simulated robot publishes no battery state; report a placeholder.
            self.say(f"My current battery level is {random.randint(0, 100)}%.")
        if params.get("is_pose"):
            self.say(
                f"I'm currently in coordinates {self.x:.3f}, {self.y:.3f} "
                f"with a {self.theta:.3f} angle from the origin."
            )
        if params.get("is_time"):
            self.say(f"The current time is {datetime.datetime.now():%H:%M:%S}.")
        if params.get("is_ongoing"):
            self.say(self.describe_last_action())
        self.log_action("status", "returning my status", params)

    def describe_last_action(self):
        if not self.action_log:
            return "I haven't performed any actions recently."
        last = self.action_log[-1]
        minutes, seconds = divmod(int(time.time() - last["timestamp"]), 60)
        ago = f"{minutes} minutes and {seconds} seconds ago" if minutes else f"{seconds} seconds ago"
        return f"The last thing I did was {last['description']}. That was {ago}."

    def handle_interrupt(self, params):
        if not params.get("is_interrupt"):
            return
        self.say("Understood! I'm canceling all actions.")
        self.action_client.cancel_all_goals()
        with self.pending_lock:
            self.pending.clear()
        self.is_busy = False
        self.log_action("interrupt", "interrupting the current action", params)

    # --- output ----------------------------------------------------------

    def say(self, text):
        rospy.loginfo(f"Robot: {text}")
        if not self.speak_enabled:
            return
        response = self.client.audio.speech.create(model="tts-1", voice=self.tts_voice, input=text)
        os.makedirs(os.path.dirname(self.speech_file), exist_ok=True)
        response.stream_to_file(self.speech_file)
        playsound(self.speech_file)

    def log_action(self, action_type, description, params=None):
        entry = {
            "timestamp": time.time(),
            "action_type": action_type,
            "description": description,
            "params": params or {},
        }
        self.action_log.append(entry)
        os.makedirs(os.path.dirname(self.history_file), exist_ok=True)
        with open(self.history_file, "a") as f:
            f.write("[ROBOT]-" + json.dumps(entry) + "\n")


if __name__ == "__main__":
    NavController()
    rospy.spin()
