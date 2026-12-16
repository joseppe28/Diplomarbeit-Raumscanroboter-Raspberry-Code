import rclpy
from rclpy.node import Node
from sensor_msgs.msg import LaserScan
import math
import serial
import time
import asyncio
import json
import struct
import requests
import numpy as np

class LidarNode(Node):

    def __init__(self):
        super().__init__('lidar_node')

        self.cloud = {}
        

        # Connection to send data
        self.pc_connection = LidarPcConnection(
            "http://192.168.1.68/DA_Server/services/daten.php"
        )

        self.current_motor_angle = 0.0 
        self.previous_motor_angle = 0.0
        # Important because the lidar cable cant be twisted more than 180 degrees, so he should turn aroudn before that
        self.current_direction = 1 
        self.switch_angle = 180
        # Because MS1-3 are installed, one STEP is a microstep of 1.8 degrees, so 1.8 / 16 = 0.1125 degrees per step
        self.MICRO_STEPING = 16
        self.ANGLE_PER_STEP = 1.8 / self.MICRO_STEPING
        self.STEPS_PER_SCAN = 64

        self.ser = serial.Serial("/dev/ttyACM0", 115200, timeout=1)

        self.subscription = self.create_subscription(
            LaserScan,
            "/scan",
            self.receive_data,
            10
        )

        self.scan_count = 0
    
    # is called when data is received and calls the converter 
    # Parameter: self, the message received from the LIDAR
    # Return: None
    async def receive_data(self, msg):
        #self.get_logger().info(f"Received LIDAR data: {msg.ranges}")

        # Convert LIDAR data to Cartesian coordinates
        converter = LidarDataConverter()
        self.cloud = converter.convert_to_3d_Cloud(
            msg.ranges,
            msg.intensities,
            msg.angle_min,
            msg.angle_increment,
            msg.range_min,
            msg.range_max,
            self.current_motor_angle
        )
        
        

        #self.get_logger().info(f"Converted to Cartesian: {self.cloud}")

        self.scan_count += 1
        if self.scan_count >= 10:
            self.move_lidar()
            self.pc_connection.send_cloud(self.cloud)
        
    def move_lidar(self):
        self.previous_motor_angle = self.current_motor_angle
        if self.current_motor_angle >= self.switch_angle or self.current_motor_angle <= -self.switch_angle:
            # Moves Backwards: TODO later make that its own function in the arduino code
            self.ser.write(b"L;" + str(-self.current_motor_angle).encode() + b"\n")
            self.current_direction = -1 * self.current_direction
            self.current_motor_angle = 0.0
        else: 
            self.get_logger().info(f"Moving LIDAR motor by: {self.current_direction}")
            movement = (self.ANGLE_PER_STEP * self.STEPS_PER_SCAN) * self.current_direction
            self.ser.write(b"L;" + str(movement).encode() + b"\n")  
            self.current_motor_angle = (self.current_motor_angle + movement)
        self.scan_count = 0      

    def find_next_destination(self) -> tuple: 
        for cords, a in self.cloud: 
            cord2d = np.array(cords[-1])
            for dir in range(360):
                rad = dir * (math.pi / 180)
                einheitsvektor = np.array((
                    math.cos(rad),
                    math.sin(rad)
                ))

                for dis in range(100): 
                    cord = cord2d + (einheitsvektor * dis)
                    if not self.is_there_a_point(np.array(cord), 5):
                        return cord

        return (0, 0)


    # checks for x,y if there is a point / point nearby especially because of comma and slight errors
    def is_there_a_point(self, cord, tol) -> bool: 

        for cords, a in self.cloud: 
            cord2d = np.array(cords[-1])
            distanceVector = np.square(cord2d -cord)
            
            distance = math.sqrt(distanceVector[0] + distanceVector[1])

            if(distance > tol):
                return False

        return True





                


                
            

                    

              
class LidarDataConverter():
    
    def __init__(self):
        pass

    # Converts the LIDAR data to a dictionary with teh coordinates and the accuracy 
    # Parameters: self, the range data, the accuracy of the points,  the minimum / start angel, the angel increment of each scan, the current angle of the motor, Max and Min range for data check
    # Return: a dictionary with the coordinates and the accuracy of each point
    def convert_to_3d_Cloud(self, ranges, intensities, angle_min, angle_increment, range_min, range_max, motor_angle):
        cloud = {}
        i = 0
        for r, a in zip(ranges, intensities):

            angle = angle_min + i * angle_increment
            i += 1

            if not self.check_data(r, range_min, range_max):
                continue

            # Zuerst ein Dreick in der X-Z Ebende um Z und eine hilfvariable d zu berechnen
            z = r * math.sin(angle)
            d = r * math.cos(angle)

            # mit d in der X-Y Ebene die fehlenden zwei Koordinaten berechnen 
            x = d * math.cos(motor_angle)
            y = d * math.sin(motor_angle)

            cloud[(x, y, z)] = a 

        return cloud

    def check_data(self, r, range_min, range_max):
        if r == 0 or math.isinf(r) or math.isnan(r):
            return False
        if r < range_min or r > range_max:
            return False
        return True




class LidarPcConnection:

    def __init__(self, server_url):
        self.server_url = server_url


    def send_cloud(self, cloud):
        data = b""

        for (x, y, z), accuracy in cloud.items():

            data += struct.pack(
                "<ffff",
                float(x),
                float(y),
                float(z),
                float(accuracy)
            )

        response = requests.post(
            self.server_url,
            data=data,
            headers={
                "Content-Type": "application/octet-stream"
            }
        )

        return response.status_code


def main():

    rclpy.init()

    node = LidarNode()
    rclpy.spin(node)

    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()