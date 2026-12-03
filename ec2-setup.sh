#!/bin/bash
# ec2-setup.sh - one-time setup of an Ubuntu 24.04 EC2 instance for Lab Assignment 3
# Installs: Docker Engine + Docker Compose plugin, Git, Python venv, Java 21, Jenkins LTS
# Usage:   bash ec2-setup.sh
set -e

echo "===== 1. Add 2 GB swap (helps small instances like t2.micro / t3.micro) ====="
if [ ! -f /swapfile ]; then
  sudo fallocate -l 2G /swapfile
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
  echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
fi

echo "===== 2. Base packages ====="
sudo apt update
sudo apt install -y ca-certificates curl gnupg git unzip python3-venv python3-pip fontconfig openjdk-21-jre

echo "===== 3. Docker Engine + Compose plugin (official Docker repo) ====="
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] \
https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo $VERSION_CODENAME) stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker

echo "===== 4. Jenkins LTS ====="
sudo wget -O /etc/apt/keyrings/jenkins-keyring.asc \
  https://pkg.jenkins.io/debian-stable/jenkins.io-2026.key
echo "deb [signed-by=/etc/apt/keyrings/jenkins-keyring.asc] https://pkg.jenkins.io/debian-stable binary/" \
  | sudo tee /etc/apt/sources.list.d/jenkins.list > /dev/null
sudo apt update
sudo apt install -y jenkins
sudo systemctl enable --now jenkins

echo "===== 5. Let 'ubuntu' and 'jenkins' users run docker without sudo ====="
sudo usermod -aG docker ubuntu
sudo usermod -aG docker jenkins
sudo systemctl restart jenkins

echo "===== Done ====="
docker --version
docker compose version
java -version 2>&1 | head -1
echo "Jenkins initial admin password:"
sudo cat /var/lib/jenkins/secrets/initialAdminPassword
echo
echo "Open http://<EC2-PUBLIC-IP>:8080 in your browser."
echo "IMPORTANT: log out and SSH back in so 'docker' works without sudo."
