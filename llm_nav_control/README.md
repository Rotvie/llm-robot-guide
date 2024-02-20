# llm-robot-control 

This repository integrates the ROS (Robot Operating System) middleware with large language models (LLMs) to enhance Human-Robot Interaction (HRI). It focuses on enabling robots to perform distinct tasks such as `Move`, `Status`, `Interrupt`, `Queuing`, and `Schedule`.

## Overview

This project leverages the capabilities of LLMs to process natural language instructions and translate them into actionable commands for robots. By interfacing with ROS, we enable precise and efficient control over robot actions, significantly improving the intuitiveness and effectiveness of HRI.

## Getting Started

### Prerequisites

Before you can start using this repository, ensure you have the following prerequisites set up:

- Ubuntu 20.04 
- ROS Noetic 
- Gazebo for robot simulation

### Initial Setup

1. **Environment Configuration**:
   
   - **OpenAI API Key**: Add your OpenAI API Key to your `.bashrc` file to use it as an environment variable for secure access.
        ```bash
        echo 'export OPENAI_API_KEY=your_api_key' >> ~/.bashrc
        source ~/.bashrc
        ```

   - **Install Dependencies**: Certain functionalities, such as text-to-speech, require additional packages.
        ```bash
        sudo apt-get install libespeak1
        ```

   - **Python Dependencies**: Navigate to the project directory and install the necessary Python packages.
        ```bash
        cd llm-robot-control
        pip3 install -r requirements.txt
        ```

2. **Project Installation**:
   
   - Clone and build the project within your ROS workspace.
        ```bash
        cd ~/catkin_ws/src
        git clone https://github.com/Rotvie/llm-robot-control.git
        cd ..
        catkin_make
        ```

### Robot Simulation

Start by simulating the robot and its environment using Gazebo. Then, activate the ROS Navigation Stack to enable the robot to receive and process goal commands, which corresponds to the `Move` task.

## Usage

### Running the API

1. **Activate the API**: Launch the API server by executing `app.py`. This script initiates a RESTful API to accept POST requests with user commands, forwarding these to ChatGPT for processing. The API then returns a JSON response with commands the robot can execute.

    ```bash
    rosrun llm-robot-control app.py
    ```

    Example response to a user request:
    ```
    *User Request*: "Move forward for 1 meter."
    *API Answer*: {"action": "move", "params": {"distance": 1, "is_forward": true}, "schedule": 0}
    ```

    The API publishes these commands to the `/voice_cmd` topic for the robot's interpreter.

2. **Robot's Interpreter**: The `ros_client.py` script listens to the `/voice_cmd` topic, parses the JSON commands, and sends goal actions to the ROS Navigation Stack. This triggers the robot's movement towards the specified target.

    ```bash
    roslaunch llm-robot-control ros_client.py
    ```

### Sending Commands to the Robot

To issue commands to the robot, send a POST request from the terminal using the following template. This example demonstrates how to direct the robot to a specific location, like "go to the lamp":

```bash
curl -s -o /dev/null -X POST -H "Content-Type: application/json" -d '{"text_command":"Go to the lamp"}' http://localhost:5000/llm-robot-control
```
