#!/usr/bin/env python3
"""A tour where the LLM decides what the robot does next (experiment).

Each time a visitor speaks, the model sees the tour state (where the robot
is, what it sees, which stops are left) and must call one of two tools:

- say: talk about the current place or answer the visitor
- go_to_and_response: lead the group to one of the remaining stops, with
  a line to say on the way

A move is turned into a move_base goal, and the robot speaks while it
drives. Stop names are an enum in the tool schema, so the model cannot
send the robot somewhere that is not on the route.

Run it with rosrun so it can read the terminal: visitors type, or speak
with _voice:=true. Type "exit" to end the tour. The route and persona are
in config/agent_tour.yaml (another file with _config:=path).
"""

import json
import os
import sys
import threading

import openai
import rospkg
import rospy
import yaml
import speech_recognition as sr
from actionlib import SimpleActionClient
from move_base_msgs.msg import MoveBaseAction

from pepper_tour_guide.tour_common import Speaker, listen, make_goal


class AgentTour:
    def __init__(self):
        rospy.init_node("agent_tour")
        default_config = os.path.join(
            rospkg.RosPack().get_path("pepper_tour_guide"), "config", "agent_tour.yaml"
        )
        with open(rospy.get_param("~config", default_config)) as f:
            config = yaml.safe_load(f)
        self.persona = config["persona"]
        self.start = config["start"]
        self.stops = config["stops"]
        self.model = rospy.get_param("~model", "gpt-3.5-turbo")
        self.voice_input = rospy.get_param("~voice", False)
        self.speaker = Speaker(rospy.get_param("~speak", True), rospy.get_param("~tts_voice", "alloy"))
        self.client = openai.OpenAI()
        self.recognizer = sr.Recognizer()
        self.action_client = SimpleActionClient("move_base", MoveBaseAction)

        self.here = self.start
        self.remaining = [stop["name"] for stop in self.stops]
        self.messages = []

    # --- LLM -------------------------------------------------------------

    def state(self):
        return json.dumps({
            "current_robot_location": self.here["name"],
            "location_description": self.here["description"],
            "robot_sees": self.here["sees"],
            "locations_to_visit": self.remaining,
        })

    def tools(self):
        say = {
            "type": "function",
            "function": {
                "name": "say",
                "description": "Say something interesting about the current place and what you see, or answer the visitor.",
                "parameters": {
                    "type": "object",
                    "properties": {"response_to_user": {"type": "string"}},
                    "required": ["response_to_user"],
                },
            },
        }
        if not self.remaining:
            return [say]
        go_to = {
            "type": "function",
            "function": {
                "name": "go_to_and_response",
                "description": "Lead the group to another stop, with a polite invitation to follow and remarks about the place.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "location": {"type": "string", "enum": self.remaining},
                        "response_to_user": {"type": "string"},
                    },
                    "required": ["location", "response_to_user"],
                },
            },
        }
        return [say, go_to]

    def decide(self, visitor_text):
        """Ask the model for the next tool call. Returns (name, arguments) or None."""
        self.messages.append({"role": "user", "content": visitor_text})
        system = {"role": "system", "content": f"{self.persona}\nThis is your current state: {self.state()}"}
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[system] + self.messages,
                tools=self.tools(),
                tool_choice="required",
                temperature=0.55,
            )
        except openai.OpenAIError as e:
            rospy.logerr(f"LLM request failed: {e}")
            return None
        calls = response.choices[0].message.tool_calls
        if not calls:
            return None
        try:
            return calls[0].function.name, json.loads(calls[0].function.arguments)
        except json.JSONDecodeError:
            rospy.logerr(f"Tool arguments are not valid JSON: {calls[0].function.arguments}")
            return None

    # --- actions ---------------------------------------------------------

    def go_to(self, name, line):
        stop = next((s for s in self.stops if s["name"] == name), None)
        if stop is None or name not in self.remaining:
            rospy.logwarn(f"Ignoring move to {name}: not a remaining stop")
            return
        rospy.loginfo(f"Going to {name}")
        speech = threading.Thread(target=self.speaker.say, args=(line,))
        speech.start()  # talk while walking, like a human guide
        self.action_client.wait_for_server()
        self.action_client.send_goal(make_goal(stop))
        self.action_client.wait_for_result()
        speech.join()
        self.here = stop
        self.remaining.remove(name)

    def next_input(self):
        if self.voice_input:
            return listen(self.recognizer)
        print("Visitor: ", end="", flush=True)
        line = sys.stdin.readline()
        return line.strip() if line else "exit"

    def run(self):
        rospy.loginfo(f"Tour starts at the {self.here['name']}. Stops: {', '.join(self.remaining)}")
        while not rospy.is_shutdown():
            text = self.next_input()
            if not text:
                continue
            if text.lower() == "exit":
                break
            decision = self.decide(text)
            if decision is None:
                self.speaker.say("Sorry, could you say that again?")
                continue
            name, args = decision
            line = args.get("response_to_user", "")
            self.messages.append({"role": "assistant", "content": line})
            if name == "go_to_and_response":
                self.go_to(args.get("location"), line)
            else:
                self.speaker.say(line)
        rospy.loginfo("Tour finished.")


if __name__ == "__main__":
    AgentTour().run()
