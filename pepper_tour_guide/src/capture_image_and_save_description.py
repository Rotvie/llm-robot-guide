#!/usr/bin/env python3

import rospy
import cv2
import os
from sensor_msgs.msg import Image
from cv_bridge import CvBridge, CvBridgeError
import rospkg
import base64
import requests
import json

# Function to convert an image to base64
def encode_image(image_path):
    with open(image_path, "rb") as image_file:
        return base64.b64encode(image_file.read()).decode('utf-8')

# Function to get the image description from OpenAI's GPT
def get_image_description(api_key, base64_image):
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}"
    }
    payload = {
        "model": "gpt-4-vision-preview",
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": "Give me a caption of this image, keep it detailed but concise"
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{base64_image}",
                            "detail": "high"
                        }
                    }
                ]
            }
        ],
        "max_tokens": 300
    }
    response = requests.post("https://api.openai.com/v1/chat/completions", headers=headers, json=payload)
    return response.json()['choices'][0]['message']['content']

# ROS callback function to handle the image capture, process, and description generation
def image_callback(msg):
    bridge = CvBridge()
    try:
        cv2_img = bridge.imgmsg_to_cv2(msg, "bgr8")
    except CvBridgeError as e:
        print(e)
    else:
        rospack = rospkg.RosPack()
        package_path = rospack.get_path('robot-tour-guide')
        image_folder = os.path.join(package_path, 'images')
        if not os.path.exists(image_folder):
            os.makedirs(image_folder)
        img_filename = os.path.join(image_folder, "camera.png")
        cv2.imwrite(img_filename, cv2_img)
        rospy.loginfo("Saved image to {}".format(img_filename))

        # Encode image to base64
        base64_image = encode_image(img_filename)
        api_key = os.getenv('OPENAI_API_KEY')
        if api_key:
            description = get_image_description(api_key, base64_image)
            data_file_path = os.path.join(package_path, 'context', 'Visual_Feedback.txt')
            with open(data_file_path, 'w') as file:
                file.write("This is what I see: " + description)
            rospy.loginfo("Description written to file: " + description)
        else:
            rospy.logerr("API Key is not set in environment variables.")

def main():
    rospy.init_node('image_captioner')
    image_topic = "/naoqi_driver/camera/front/image_raw"
    rospy.Subscriber(image_topic, Image, image_callback)
    rate = rospy.Rate(0.2)  # 1Hz
    rospy.loginfo("Image captioner initialized, subscribing to {}".format(image_topic))
    while not rospy.is_shutdown():
        rospy.spin()
        rate.sleep()

if __name__ == '__main__':
    main()

