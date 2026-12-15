import struct
import requests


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