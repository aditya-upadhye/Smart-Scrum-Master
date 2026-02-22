

Pre-requisite: Docker engine and Docker Compose installed. Check with the command below. This command should pull the hello-world image and print 'hello from docker' in the console

              docker run hello-world



In this first step, you will prepare your Ubuntu system for the OpenSearch deployment. You'll need to disable SWAP and paging, then you'll increase the max memory map via the '/etc/sysctl.conf' file.

Run the below command to disable the swap on your system. The 'sed' command here will disable swap permanently via the '/etc/fstab' file by adding comment '#' to the beginning of the line swap configuration. The 'swapoff' command will disable swap in the current session.

              sudo sed -i '/ swap / s/^\(.*\)$/#\1/g' /etc/fstab
              sudo swapoff -a
			  
			  
Next, verify the swap status via the below command. If disabled, you should get an output '0' in the swap section.

              free -m


Lastly, you'll add the configuration to the '/etc/sysctl.conf' file to increase the max memory maps on your Ubuntu system.

Run the below command to add the parameter 'vm.max_map_count=262144' to the end of the line of the '/etc/sysctl.conf' file. Then, apply the changes via the 'sysctl -p' command.

              #sudo echo "vm.max_map_count=262144" >> /etc/sysctl.conf
              #this failed, the following worked
              sudo su -
              echo "vm.max_map_count=262144" >> /etc/sysctl.conf
              exit
              sudo sysctl -p
Now verify the max memory maps by running the below command. If successful, your max memory map should be '262144'.

              cat /proc/sys/vm/max_map_count
			  
			  
			  
Now, go into the opensearch folder and run the following command to bring up OpenSearch

              docker-compose up -d
			  
Check the status of the containers by the command below:

              docker ps

Once the containers are up, you can access the OpenSearch dashboard at http://localhost:5601 and the credentials are UserName: admin , Password: admin		 
However, the OpenSearch server runs on https://localhost:9200 


Run src\smart_chat\vectorize.py to index any pdfs that are placed in services\smart-chat\src\smart_chat\documents folder to OpenSearch. Modify the index_name (mobius_articles) in both vectorize.py and retrieval.py as needed. 
			  
