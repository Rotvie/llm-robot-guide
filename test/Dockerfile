# End-to-end check of llm_nav_control on ROS Noetic, without a robot or an API key.
# From the repository root:
#   docker build -f test/Dockerfile -t llm-robot-guide-test . && docker run --rm llm-robot-guide-test
FROM ros:noetic-ros-base
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3-pip curl portaudio19-dev python3-gi gir1.2-gstreamer-1.0 gstreamer1.0-plugins-base \
    ros-noetic-move-base-msgs ros-noetic-tf ros-noetic-actionlib ros-noetic-cv-bridge \
    && rm -rf /var/lib/apt/lists/*
COPY llm_nav_control/requirements.txt /tmp/llm.txt
COPY pepper_tour_guide/requirements.txt /tmp/tour.txt
RUN pip3 install --upgrade pip && pip3 install -r /tmp/llm.txt -r /tmp/tour.txt
COPY . /ws/src/llm-robot-guide
RUN . /opt/ros/noetic/setup.sh && cd /ws && catkin_make
CMD ["bash", "/ws/src/llm-robot-guide/test/run_test.sh"]
