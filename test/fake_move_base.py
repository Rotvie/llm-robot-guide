#!/usr/bin/env python3
"""Fake move_base: accepts goals, 'drives' 3 s, then succeeds and teleports amcl_pose there."""
import rospy, actionlib
from move_base_msgs.msg import MoveBaseAction, MoveBaseResult
from geometry_msgs.msg import PoseWithCovarianceStamped
rospy.init_node("move_base")
pub = rospy.Publisher("/amcl_pose", PoseWithCovarianceStamped, queue_size=1, latch=True)
pose = PoseWithCovarianceStamped(); pose.pose.pose.orientation.w = 1.0
def execute(goal):
    p = goal.target_pose.pose
    rospy.loginfo("FAKE_MB goal x=%.2f y=%.2f qz=%.2f qw=%.2f" % (p.position.x, p.position.y, p.orientation.z, p.orientation.w))
    for _ in range(30):
        if server.is_preempt_requested():
            rospy.loginfo("FAKE_MB preempted"); server.set_preempted(); return
        rospy.sleep(0.1)
    pose.pose.pose = p; pub.publish(pose)
    rospy.loginfo("FAKE_MB reached"); server.set_succeeded(MoveBaseResult())
server = actionlib.SimpleActionServer("move_base", MoveBaseAction, execute, auto_start=False)
server.start(); pub.publish(pose); rospy.spin()
