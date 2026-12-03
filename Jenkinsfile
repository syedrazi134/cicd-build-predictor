// Part (c) - Jenkins declarative pipeline (Jenkins runs on the AWS EC2 instance,
// so the Deploy stage runs the container directly on that EC2 instance)
pipeline {
    agent any

    environment {
        DOCKERHUB_USER = 'syedrazi'
        IMAGE_NAME     = "${DOCKERHUB_USER}/cicd-build-predictor"
        IMAGE_TAG      = "v${BUILD_NUMBER}"                  // unique tag per Jenkins build
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm                                 // pulls code from the GitHub repo
            }
        }

        stage('Build Docker Image') {
            steps {
                sh 'docker build -t $IMAGE_NAME:$IMAGE_TAG -t $IMAGE_NAME:latest .'
            }
        }

        stage('Push Docker Image') {
            steps {
                // 'dockerhub-creds' = ID of a "Username with password" credential in Jenkins
                withCredentials([usernamePassword(credentialsId: 'dockerhub-creds',
                                                  usernameVariable: 'DH_USER',
                                                  passwordVariable: 'DH_PASS')]) {
                    sh '''
                        echo "$DH_PASS" | docker login -u "$DH_USER" --password-stdin
                        docker push $IMAGE_NAME:$IMAGE_TAG
                        docker push $IMAGE_NAME:latest
                    '''
                }
            }
        }

        stage('Deploy Application') {
            steps {
                sh '''
                    mkdir -p test/output
                    docker compose down || true
                    docker compose pull
                    docker compose up --abort-on-container-exit
                    echo "===== predictions.csv ====="
                    head -n 15 test/output/predictions.csv
                '''
            }
        }
    }

    post {
        success {
            archiveArtifacts artifacts: 'test/output/predictions.csv', fingerprint: true
        }
        always {
            sh 'docker logout || true'
        }
    }
}
