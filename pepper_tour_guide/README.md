# Robot Tour Guide

This repository contains the implementation of a robot tour guide, leveraging the Robot Operating System (ROS) and OpenAI models.

Click this **[link](https://youtu.be/R8hNLFqQFxI?si=dtJy2Lu9-kCyuwDr)** to view a demo of the code executed on the Pepper robot.

## Getting Started

Before diving into the setup, ensure you have ROS Noetic installed on your system.

### Setup Instructions

Follow these steps to set up the environment for the robot tour guide:

1. **Update pip, setuptools, and wheel**

   ```bash
   pip3 install --upgrade pip setuptools wheel
   ```

2. **Install System Dependencies**

   Install the required packages using `apt`:

   ```bash
   sudo apt install build-essential portaudio19-dev
   ```

3. **Install Python Dependencies**

   Clone this repository and navigate to the project directory. Then, install the required Python packages:

   ```bash
   pip install -r requirements.txt
   ```

## Running the Project

After completing the setup, you can test the repository in two ways: on simulation or on the actual robot.


### Simulation

You can run the robot tour guide by following these steps:

1. Launch the ROS core:

   ```bash
   roscore
   ```

2. In a new terminal, run the corresponding tour sequence script. Make sure to have the robot running in Gazebo and the ROS Navigation Stack enabled beforehand:

   ```bash
   rosrun robot-tour-guide simulation_a1_tour_sequence_1.py
   ```


### Actual robot

For the actual robot implementation, tests were performed using the Pepper Robot. 

1. **Turning on and network settings:** Turn on the Pepper robot and ensure that the robot and your host machine are both connected to the same local network with internet access. To begin, access the robot's interface through your browser at the following address after powering on the robot: [http://192.168.1.10](http://192.168.1.10) to verify the adequate connection. 

2. **Integrating Pepper with ROS:** To integrate the Pepper Robot's API with ROS, a host machine is required for interaction. Start by installing the necessary dependencies on the host machine with the following command:

	```bash
	sudo apt-get install ros-noetic-naoqi-driver ros-noetic-naoqi-core ros-noetic-bridge-msgs ros-noetic-pepper-meshes
	```
	Next, build the naoqi_driver package from source following the instructions provided at [https://wiki.ros.org/pepper/Tutorials](https://wiki.ros.org/pepper/Tutorials). With the package built, you can now interface the robot with ROS by exposing the robot's topics for you to interact with. Run `roscore` in a terminal and execute the command below in another terminal window:

	```bash
	roslaunch naoqi_driver naoqi_driver.launch nao_ip:=192.168.1.10 network_interface:=wlp2s0
	``` 
	
3. **Add captioning from camera to context:**  To get the caption of the image from the camera and write a txt file for context such that the LLM can access it, run the following in a new terminal. 

	```bash
	rosrun robot-tour-guide capture_image_and_save_description.py 
	```	

4. **Making Pepper a robot tour guide:**  Now you should be able to run in another terminal the script for initiating the tour sequence. 

	```bash
	rosrun robot-tour-guide real_pepper_tour_sequence_main.py 
	```

## Troubleshooting 

- **Audio:** If you encounter a crash due to an Audio error while working with the actual Pepper, disable the audio feature by setting audio_enabled to false in boot_config.json. This solution is detailed in the following GitHub issue: https://github.com/jsk-ros-pkg/jsk_robot/issues/1474. This implies that you need a microphone connected to your host machine since the Pepper's own microphone cannot be relied upon while interfacing with ROS. 


## Contributing

We welcome contributions! If you have improvements or bug fixes, please open a pull request or an issue.

## License

This project is licensed under the MIT License - see the [LICENSE.md](LICENSE.md) file for details.
