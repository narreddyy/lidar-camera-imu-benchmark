#!/usr/bin/env python3
"""Republish a Livox built-in IMU topic with linear acceleration converted from g to m/s^2.

Livox IMUs (Mid-360, Avia) report linear acceleration in units of g. SR-LIVO uses the
values directly as m/s^2, so on Livox IMU data it fails to cancel gravity and diverges.
This node changes ONLY the unit of linear_acceleration (x 9.80665). Header/timestamps,
orientation and angular velocity are passed through unchanged.

Parameters (private): ~input  (default /livox/mid360/imu)
                      ~output (default /livox/mid360/imu_ms2)
"""
import rospy
from sensor_msgs.msg import Imu

G = 9.80665  # standard gravity, m/s^2 per g


def main():
    rospy.init_node("imu_g_to_ms2")
    src = rospy.get_param("~input", "/livox/mid360/imu")
    dst = rospy.get_param("~output", "/livox/mid360/imu_ms2")
    pub = rospy.Publisher(dst, Imu, queue_size=2000)

    def callback(msg):
        msg.linear_acceleration.x *= G
        msg.linear_acceleration.y *= G
        msg.linear_acceleration.z *= G
        pub.publish(msg)

    rospy.Subscriber(src, Imu, callback, queue_size=2000, tcp_nodelay=True)
    rospy.loginfo("imu_g_to_ms2: %s (g) -> %s (m/s^2)", src, dst)
    rospy.spin()


if __name__ == "__main__":
    main()
