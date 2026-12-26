#!/bin/bash
# Creates everything we need on AWS. Run it once, in Git Bash:   bash hosting/create.sh
# Running it again does no harm: what exists already is left alone.
#
#   visitor --https--> our server: nginx --+--> the files of the screens
#                                          +--> /api/ --> the backend --> PostgreSQL
#
# Before, sign in:   aws login --profile call-copilot --region ap-south-1
set -euo pipefail
cd "$(dirname "$0")"
source ./names.sh

echo "1. The key to the server. It stays on this laptop, in a folder that Git ignores."
mkdir -p "$(dirname "$KEY")"
[ -f "$KEY" ] || ssh-keygen -q -t ed25519 -N "" -C call-copilot -f "$KEY"
found aws ec2 describe-key-pairs --filters "Name=key-name,Values=$NAME" --query 'KeyPairs[].KeyName' ||
  aws ec2 import-key-pair --key-name "$NAME" --public-key-material "fileb://$KEY.pub" > /dev/null

echo "2. The firewall. Everybody may use the website. deploy.sh opens one more door, for us."
network=$(aws ec2 describe-vpcs --filters Name=is-default,Values=true --query 'Vpcs[0].VpcId')
group=$(group_id "$NAME")
[ "$group" != None ] || group=$(aws ec2 create-security-group --group-name "$NAME" --vpc-id "$network" \
  --description "Call Copilot server" --query GroupId)
for port in 80 443; do
  aws ec2 authorize-security-group-ingress --group-id "$group" --protocol tcp --port $port --cidr 0.0.0.0/0 \
    > /dev/null 2>&1 || true # it is open already
done

echo "3. The server."
server=$(server_id)
if [ "$server" = None ]; then
  image=$(aws ec2 describe-images --owners amazon --query 'sort_by(Images,&CreationDate)[-1].ImageId' \
    --filters 'Name=name,Values=al2023-ami-2023.*-kernel-6.18-arm64')
  # HttpTokens=required protects the server's own AWS information from being read through a web request.
  # CpuCredits=standard: when the server is busy for long it gets slower, instead of costing more.
  server=$(aws ec2 run-instances --image-id "$image" --instance-type t4g.micro --key-name "$NAME" \
    --security-group-ids "$group" --user-data "fileb://server-setup.sh" \
    --block-device-mappings 'DeviceName=/dev/xvda,Ebs={VolumeSize=10,VolumeType=gp3,Encrypted=true}' \
    --metadata-options HttpTokens=required --credit-specification CpuCredits=standard \
    --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=$NAME}]" \
      "ResourceType=volume,Tags=[{Key=Name,Value=$NAME}]" \
    --query 'Instances[0].InstanceId')
fi
aws ec2 wait instance-running --instance-ids "$server"

echo "4. Its address on the internet."
if [ "$(address)" = None ]; then
  aws ec2 allocate-address --tag-specifications "ResourceType=elastic-ip,Tags=[{Key=Name,Value=$NAME}]" > /dev/null
fi
aws ec2 associate-address --instance-id "$server" --public-ip "$(address)" > /dev/null

echo "Done. In the DNS settings of the domain, add:   A   $DOMAIN   $(address)"
echo "Then, in this order:   bash hosting/deploy.sh   and with keys, https and admin behind it."
