# LLM Robot Guide

[![test](https://github.com/Rotvie/llm-robot-guide/actions/workflows/test.yml/badge.svg)](https://github.com/Rotvie/llm-robot-guide/actions/workflows/test.yml)

Talk to a robot in plain language and it moves. A large language model turns a command into an action for the ROS Navigation Stack, and a robot tour guide answers visitors' questions about what it sees and where it is.

Built during a research internship at the School of Computer Science and Informatics, Cardiff University, in early 2024. It ran on a Unitree A1 quadruped in Gazebo and on a real SoftBank Pepper.

![The simulated A1 following typed commands such as "go to the big table and make pizza"](docs/a1-sim.gif)

<p align="center">
  <a href="https://youtu.be/R8hNLFqQFxI"><img src="docs/pepper-tour.gif" width="240" alt="Pepper at Cardiff University: a visitor asks to see the tables, Pepper says &quot;Sure&quot;, drives there and explains the lab"></a>
  <br>
  <em>Pepper giving a tour at Cardiff University. <a href="https://youtu.be/R8hNLFqQFxI">Watch the full video on YouTube</a>.</em>
</p>

## What it does

**`llm_nav_control`: commands to actions.** You type or say a command in a web page. An LLM maps it to one JSON action from a small ontology, and a ROS node runs it.

| Say | Action |
|---|---|
| "Go to the lamp in 20 seconds" | `go_to_goal`, scheduled |
| "Move back 2 meters", "Rotate 180 degrees" | `move`, `rotate` relative to the current pose |
| "Where are you?", "What are you doing?" | `status`: pose, time, last action |
| "Stop right there" | `interrupt`: cancel the goal and clear the queue |

Actions wait in a queue by their scheduled time, motion waits while the robot is busy, and status or interrupt run at once. The robot answers out loud. Requests and actions go to a history log. Three front-ends share one server: typed text, the browser's speech recognition, and [whisper.cpp](https://github.com/ggerganov/whisper.cpp) running in the page.

**`pepper_tour_guide`: a tour guide.** Pepper introduces itself, asks where to go, matches the place and drives there. At each stop it describes the place and answers questions with retrieval (LlamaIndex) over a small context folder. A vision model keeps a caption of the camera in that folder, so "what can you see?" works too. `sim_tour.py` is the scripted version for the simulated A1.

**Agent tour (experiment).** In `agent_tour.py` the LLM runs the tour itself through tool calls. After each thing a visitor says, the model sees where the robot is, what it sees and which stops are left. It then either talks (`say`) or leads the group to a stop (`go_to_and_response`), and the robot speaks while it drives. The remaining stops are an enum in the tool schema, so the model can only choose places on the route.

```mermaid
flowchart LR
    subgraph llm_nav_control
        UI["Web page<br/>text · speech · Whisper"] -->|POST /command| S[command_server]
        S <-->|prompt / JSON action| LLM[(OpenAI chat)]
        S -->|/voice_cmd| C[nav_controller]
        C -->|goal| MB[move_base]
        AMCL[amcl] -->|/amcl_pose| C
    end
    subgraph pepper_tour_guide
        MIC[Host mic] --> T[pepper_tour]
        T -->|/speech| P[Pepper via naoqi_driver]
        T -->|goal| MB2[move_base]
        CAM[Pepper camera] --> CAP[camera_captioner] -->|caption| CTX[(context/)]
        CTX -->|retrieval| T
    end
```

## Setup

Ubuntu 20.04 with ROS Noetic, an OpenAI API key, and a robot in Gazebo with the ROS Navigation Stack running (the A1 was used here).

```bash
sudo apt install portaudio19-dev python3-gi gir1.2-gstreamer-1.0   # PyAudio, playsound (Ubuntu Desktop has the last two)
cd ~/catkin_ws/src
git clone https://github.com/Rotvie/llm-robot-guide.git
pip3 install --upgrade pip   # Ubuntu 20.04's pip ignores version conflicts
pip3 install -r llm-robot-guide/llm_nav_control/requirements.txt \
             -r llm-robot-guide/pepper_tour_guide/requirements.txt
cd .. && catkin_make && source devel/setup.bash
export OPENAI_API_KEY=...
```

## Run

**Commands.** With the simulation and `move_base` running:

```bash
roslaunch llm_nav_control llm_nav_control.launch
```

Open <http://localhost:5000> (text), `/voice` (browser speech, Chrome) or `/whisper` (download a model first, see [`static/whisper`](llm_nav_control/static/whisper/README.md)). Or call the API directly:

```bash
curl -X POST localhost:5000/command -H 'Content-Type: application/json' \
     -d '{"text_command": "Go to the lamp"}'
# {"action": "go_to_goal", "params": {"location": {"type": "str", "value": "lamp"}}, "schedule": 0}
```

Named places are in [`config/locations.yaml`](llm_nav_control/config/locations.yaml).

**Simulated tour.**

```bash
roslaunch pepper_tour_guide sim_tour.launch
```

**Agent tour.** With the simulation and `move_base` running, type to the guide in the terminal (or add `_voice:=true` to speak):

```bash
rosrun pepper_tour_guide agent_tour.py
```

The route and persona are in [`config/agent_tour.yaml`](pepper_tour_guide/config/agent_tour.yaml).

**Pepper.** Put Pepper and the host on the same network. Install the driver and build [naoqi_driver](https://wiki.ros.org/pepper/Tutorials) from source. `pepper_tour.py` also needs the NAOqi Python SDK (`import qi`) on the host.

```bash
sudo apt install ros-noetic-naoqi-driver ros-noetic-naoqi-core ros-noetic-bridge-msgs ros-noetic-pepper-meshes
roslaunch naoqi_driver naoqi_driver.launch nao_ip:=<pepper-ip> network_interface:=<host-interface>
roslaunch pepper_tour_guide pepper_tour.launch pepper_ip:=<pepper-ip>
```

Texts and places are in [`config/pepper_tour.yaml`](pepper_tour_guide/config/pepper_tour.yaml); add documents to [`context/`](pepper_tour_guide/context) to widen what Pepper can answer. If naoqi_driver crashes with an audio error, set `audio_enabled` to false in its `boot_config.json` ([jsk_robot#1474](https://github.com/jsk-ros-pkg/jsk_robot/issues/1474)). Pepper's microphone is then unavailable, so the tour listens through a microphone on the host and mutes it while Pepper speaks.

## Test

A container builds both packages on ROS Noetic and runs them against a fake `move_base` and a fake OpenAI endpoint. It sends commands over HTTP and checks every goal the robot receives: navigation, relative moves and turns, the busy queue, status while busy, interrupt and scheduling. It also walks the agent tour through its route and starts the other tour nodes. No robot or API key needed; CI runs it on every push.

```bash
docker build -f test/Dockerfile -t llm-robot-guide-test . && docker run --rm llm-robot-guide-test
```

## Status

A 2024 research prototype that ran on the simulated A1 and on a real Pepper, as the videos above show. It targets ROS Noetic and the OpenAI models of the time (`gpt-3.5-turbo`, `gpt-4-vision-preview`, `tts-1`); some of those models are retired, so pass another one with the `model` param.

The 2024 commits hold the code as it ran. The 2026 commits tidy it up: one server instead of three, settings in config files, bug fixes, pinned dependencies. `llm_nav_control` and the agent tour are checked end to end on ROS Noetic by the test above. The Pepper tour needs the robot and its NAOqi SDK, so after the cleanup it was only checked to build and launch.

## Acknowledgements

Supervised by Carolina Fuentes Toro and Fernando Alva Manchego at Cardiff University, during the REPUcs research programme for Peruvian undergraduates. The in-browser Whisper page is adapted from the `stream.wasm` example of whisper.cpp (MIT).

## License

[MIT](LICENSE)
