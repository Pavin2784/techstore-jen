pipeline {
    agent any

    options {
        timestamps()
        disableConcurrentBuilds()
        timeout(time: 30, unit: 'MINUTES')
        buildDiscarder(logRotator(numToKeepStr: '15'))
    }

    environment {
        DOCKERHUB_USERNAME = 'pavinb'
        IMAGE_REPO         = 'techstore'
        IMAGE_TAG          = "v${BUILD_NUMBER}"

        K8S_DEPLOYMENT     = 'techstore-django'
        K8S_CONTAINER      = 'techstore'
        K8S_INIT_CONTAINER = 'migrate'
        K8S_NAMESPACE      = 'techstore'

        KUBECONFIG         = '/var/lib/jenkins/.kube/config'
    }

    stages {

        stage('Checkout SCM') {
            steps {
                checkout scm
            }
        }

        stage('Build Docker Image') {
            steps {
                sh '''
                    set -e

                    IMAGE="$DOCKERHUB_USERNAME/$IMAGE_REPO:$IMAGE_TAG"

                    echo "Building Docker image: $IMAGE"

                    docker build -t "$IMAGE" ./app
                '''
            }
        }

        stage('Run Tests') {
            steps {
                sh '''
                    set -e

                    IMAGE="$DOCKERHUB_USERNAME/$IMAGE_REPO:$IMAGE_TAG"

                    echo "Running Django tests..."

                    docker run --rm "$IMAGE" \
                        python manage.py test --noinput -v 2
                '''
            }
        }

        stage('Docker Login') {
            steps {
                withCredentials([
                    usernamePassword(
                        credentialsId: 'docker',
                        usernameVariable: 'DOCKER_USER',
                        passwordVariable: 'DOCKER_PASS'
                    )
                ]) {
                    sh '''
                        set +x

                        echo "$DOCKER_PASS" | docker login \
                            -u "$DOCKER_USER" \
                            --password-stdin
                    '''
                }
            }
        }

        stage('Push to Docker Hub') {
            steps {
                sh '''
                    set -e

                    IMAGE="$DOCKERHUB_USERNAME/$IMAGE_REPO:$IMAGE_TAG"

                    echo "Pushing Docker image: $IMAGE"

                    docker push "$IMAGE"
                '''
            }
        }

        stage('Apply Kubernetes') {
            steps {
                script {
                    env.DEPLOY_STARTED = 'true'
                }

                sh '''
                    set -e

                    IMAGE="$DOCKERHUB_USERNAME/$IMAGE_REPO:$IMAGE_TAG"

                    echo "Checking Kubernetes connection..."

                    kubectl cluster-info

                    echo "Creating namespace..."

                    kubectl apply -f k8s/namespace.yaml

                    echo "Checking Kubernetes Secret..."

                    kubectl get secret techstore-secrets \
                        -n "$K8S_NAMESPACE" >/dev/null 2>&1 || {
                        echo "ERROR: Secret techstore-secrets not found."
                        echo "Run scripts/create-secrets.sh on EC2 first."
                        exit 1
                    }

                    echo "Secret found successfully."

                    echo "Applying Persistent Volume..."

                    kubectl apply -f k8s/pv.yaml

                    echo "Applying MySQL PVC..."

                    kubectl apply -f k8s/mysql-pvc.yaml \
                        -n "$K8S_NAMESPACE"

                    echo "Applying MySQL Deployment..."

                    kubectl apply -f k8s/mysql-deployment.yaml \
                        -n "$K8S_NAMESPACE"

                    echo "Applying Kubernetes Services..."

                    kubectl apply -f k8s/services.yaml \
                        -n "$K8S_NAMESPACE"

                    echo "Applying Ingress..."

                    kubectl apply -f k8s/ingress.yaml \
                        -n "$K8S_NAMESPACE"

                    echo "Waiting for MySQL..."

                    kubectl rollout status deployment/techstore-mysql \
                        -n "$K8S_NAMESPACE" \
                        --timeout=300s

                    echo "Updating Django deployment image..."

                    sed -i "s|image: pavinb/techstore:latest|image: $IMAGE|g" \
                        k8s/django-deployment.yaml

                    echo "Applying Django Deployment..."

                    kubectl apply -f k8s/django-deployment.yaml \
                        -n "$K8S_NAMESPACE"

                    echo "Kubernetes resources applied successfully."
                '''
            }
        }

        stage('Rollout Status') {
            steps {
                sh '''
                    set -e

                    echo "Waiting for Django deployment..."

                    kubectl rollout status deployment/$K8S_DEPLOYMENT \
                        -n "$K8S_NAMESPACE" \
                        --timeout=300s

                    echo "Checking Kubernetes pods..."

                    kubectl get pods \
                        -n "$K8S_NAMESPACE" \
                        -o wide

                    echo "Checking Kubernetes services..."

                    kubectl get services \
                        -n "$K8S_NAMESPACE"

                    echo "Checking deployment image..."

                    kubectl get deployment "$K8S_DEPLOYMENT" \
                        -n "$K8S_NAMESPACE" \
                        -o jsonpath='{.spec.template.spec.initContainers[?(@.name=="migrate")].image}{"\\n"}{.spec.template.spec.containers[?(@.name=="techstore")].image}{"\\n"}'
                '''
            }
        }
    }

    post {

        success {
            echo '===================================='
            echo 'TECHSTORE DEPLOYMENT SUCCESSFUL!'
            echo '===================================='

            echo "Docker Image: ${DOCKERHUB_USERNAME}/${IMAGE_REPO}:${IMAGE_TAG}"
            echo "Namespace: ${K8S_NAMESPACE}"
            echo 'Application deployment completed.'
        }

        failure {
            echo '===================================='
            echo 'TECHSTORE DEPLOYMENT FAILED!'
            echo '===================================='

            script {
                if (env.DEPLOY_STARTED == 'true') {

                    sh '''
                        echo "Checking Kubernetes resources..."

                        kubectl get all -n "$K8S_NAMESPACE" || true

                        echo "Checking PVC..."

                        kubectl get pvc -n "$K8S_NAMESPACE" || true

                        echo "Checking deployment details..."

                        kubectl describe deployment/$K8S_DEPLOYMENT \
                            -n "$K8S_NAMESPACE" || true

                        echo "Checking Django migration logs..."

                        kubectl logs deployment/$K8S_DEPLOYMENT \
                            -n "$K8S_NAMESPACE" \
                            -c migrate \
                            --tail=80 || true

                        echo "Checking Django container logs..."

                        kubectl logs deployment/$K8S_DEPLOYMENT \
                            -n "$K8S_NAMESPACE" \
                            -c "$K8S_CONTAINER" \
                            --tail=50 || true

                        echo "Checking recent events..."

                        kubectl get events \
                            -n "$K8S_NAMESPACE" \
                            --sort-by='.lastTimestamp' || true
                    '''
                } else {
                    echo 'Pipeline failed before Kubernetes deployment.'
                }
            }
        }

        always {
            echo '===================================='
            echo 'PIPELINE EXECUTION COMPLETED'
            echo '===================================='
        }

        cleanup {
            sh 'docker image prune -f || true'
        }
    }
}