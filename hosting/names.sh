# What our things on AWS are called, and how to find them again. Used by create.sh and deploy.sh.
#
# The scripts look everything up by name, so there is no list of ids that could get out of date.
export AWS_PROFILE=call-copilot AWS_REGION=ap-south-1 AWS_PAGER="" AWS_DEFAULT_OUTPUT=text
export MSYS_NO_PATHCONV=1 # stops Git Bash from turning things like /aws into a Windows path

NAME=call-copilot
DOMAIN=copilot.ankit.ninja
# The main project folder, also when this runs in a second copy of it.
PROJECT=$(cygpath -m "$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")")
KEY=$PROJECT/.local/aws/server-key

# Whether a list command finds anything.
found() { [ -n "$("$@")" ]; }

server_id() {
  aws ec2 describe-instances --query 'Reservations[].Instances[]|[0].InstanceId' --filters \
    "Name=tag:Name,Values=$NAME" 'Name=instance-state-name,Values=pending,running,stopping,stopped'
}
group_id() {
  aws ec2 describe-security-groups --filters "Name=group-name,Values=$1" --query 'SecurityGroups[0].GroupId'
}
# The server's address on the internet. It is reserved for us, so it stays the same after a restart.
address() {
  aws ec2 describe-addresses --filters "Name=tag:Name,Values=$NAME" --query 'Addresses[0].PublicIp'
}
