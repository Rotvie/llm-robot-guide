#!/usr/bin/env python3
"""Caption what Pepper's camera sees and add it to the tour's context.

Every few seconds the latest camera frame is sent to a vision model and
the caption is written to context/camera_caption.txt, so the tour can
answer questions such as "what can you see?".
"""

import base64
import os

import cv2
import rospy
from cv_bridge import CvBridge, CvBridgeError
from openai import OpenAI
from sensor_msgs.msg import Image

from pepper_tour_guide.tour_common import CONTEXT_DIR

CAPTION_FILE = os.path.join(CONTEXT_DIR, "camera_caption.txt")
PROMPT = "Give me a caption of this image, keep it detailed but concise"


class CameraCaptioner:
    def __init__(self):
        rospy.init_node("camera_captioner")
        self.model = rospy.get_param("~model", "gpt-4-vision-preview")
        self.period = rospy.Duration(rospy.get_param("~period", 5.0))
        topic = rospy.get_param("~image_topic", "/naoqi_driver/camera/front/image_raw")
        self.client = OpenAI()
        self.bridge = CvBridge()
        self.last_caption = rospy.Time(0)
        # buff_size large enough for one raw frame, so queue_size=1 really drops old frames
        rospy.Subscriber(topic, Image, self.on_image, queue_size=1, buff_size=2**24)
        rospy.loginfo(f"Captioning {topic} every {self.period.to_sec():.0f} s")

    def on_image(self, msg):
        if rospy.Time.now() - self.last_caption < self.period:
            return
        self.last_caption = rospy.Time.now()
        try:
            frame = self.bridge.imgmsg_to_cv2(msg, "bgr8")
        except CvBridgeError as e:
            rospy.logerr(e)
            return
        ok, jpeg = cv2.imencode(".jpg", frame)
        if not ok:
            return
        caption = self.caption(base64.b64encode(jpeg).decode("utf-8"))
        with open(CAPTION_FILE, "w") as f:
            f.write("This is what I see: " + caption)
        rospy.loginfo(f"Caption: {caption}")

    def caption(self, image_b64):
        response = self.client.chat.completions.create(
            model=self.model,
            max_tokens=300,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": PROMPT},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{image_b64}",
                                "detail": "high",
                            },
                        },
                    ],
                }
            ],
        )
        return response.choices[0].message.content


if __name__ == "__main__":
    CameraCaptioner()
    rospy.spin()
