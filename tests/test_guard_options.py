"""The guard reads options as each program does, so a value can't pass for a command and a command can't hide behind an option."""
import unittest
from test_guard import Hooked

CLOUD_HOLD = r"""
aws rds delete-db-instance --db-instance-identifier test-db
aws lambda delete-function --function-name get-user
aws --region us-east-1 lambda delete-function --function-name x --output list
aws s3 rm s3://b/list
aws s3 rm list
aws ec2 start-instances --instance-ids i-1
aws ec2 stop-instances --instance-ids i-1
aws ssm start-session --target i-1
aws configure set region list
aws --unknown list s3 rm s3://b/x
aws lambda invoke --function-name x help.json
aws dynamodb delete-item --table-name -h
gcloud run deploy test-api
gcloud run services delete list
gcloud compute instances delete get-me
gcloud compute instances start x
gcloud functions call test
gcloud secrets versions access latest --secret list
gcloud projects add-iam-policy-binding test
gcloud --unknown list run deploy x
az vm start -n x
az vm delete -n list
az group delete --name show
az webapp log config --name x
az storage blob upload --name list
heroku config:set A=1
heroku config:unset A
heroku config:edit
heroku auth:token
supabase config push
kubectl auth reconcile -f x.yml
kubectl --as get delete pod x
helm --unknown list uninstall x
vercel --token list deploy
kubectl delete pod --grace-period -h
eas build --auto-submit
helm upgrade x chart --version 1.2.3
gcloud app deploy app.yaml --version v1
aws rds delete-db-instance --db-instance-identifier --help
""".strip().split("\n")

CLOUD_PASS = r"""
aws ec2 describe-instances --filters Name=tag:x,Values=delete
aws --profile delete s3 ls
aws --region us-east-1 --output json sts get-caller-identity
aws --no-cli-pager lambda get-function --function-name delete-user
aws logs tail /x --follow
aws logs start-query --log-group-name x --query-string y
aws ec2 wait instance-running --instance-ids i-1
aws configure list
aws configure get region
aws sso login
aws s3 ls s3://b --recursive
aws rds delete-db-instance --help
gcloud compute instances list --filter delete
gcloud --project x run services describe deploy
gcloud beta run services list
gcloud config list
gcloud iam service-accounts keys list --iam-account x
gcloud auth login
gcloud builds log 1
gcloud container clusters describe x
az vm list -g x
az --output table vm list
az group show --name delete
az account show
az webapp log tail -n x
heroku config
heroku config:get A
heroku logs --tail -a x
firebase emulators:start
firebase emulators:exec 'npm test'
kubectl get pods -l app=delete
kubectl --kubeconfig x -n y get pods
kubectl config use-context x
kubectl delete pod --help
helm --kube-context x list
helm repo add a https://a.example
terraform -chdir=x plan
terraform init
terraform --version
aws --version
kubectl --help
supabase start
eas build:list
""".strip().split("\n")

HOLD = r"""
git push --dry-run --no-dry-run origin x:main
git push -n --no-dry-run origin main
git push --dry-run --no-dry origin main
git push -o --dry-run origin main
git push --push-option --help origin main
git push --repo -n origin main
git push origin main -- --dry-run
git push --dry-run --receive-pack=./x origin main
gh pr comment 5 --body --help
gh pr comment 5 -b -h
gh pr comment 5 --body x -- --help
gh pr merge 5 --subject --version
gh issue close 3 --comment -h
glab mr note 3 -m --help
gh api -iXDELETE repos/a/b
gh api -iX DELETE repos/a/b
gh api -X=DELETE repos/a/b
gh api repos/a/b/issues -if title=x
gh api repos/a/b/issues -iF title=x
gh api repos/a/b/issues -ftitle=x
gh api repos/a/b -X GET -X DELETE
gh api -X DELETE repos/a/b -H graphql
gh api -X DELETE repos/a/b --jq graphql
gh api repos/a/b --unknown
glab api -iXPOST projects/1/issues
gh pr --subject list merge 5
gh --subject pr pr merge 5
gh pr --body view comment 5
gh repo -d list delete a/b
glab mr --message list merge 3
curl -X GET -d @file https://a.example
curl -X HEAD --data x https://a.example
curl -XGET --json @file https://a.example
curl --request GET -F a=@b https://a.example
curl -sd x https://a.example
curl --dat x https://a.example
curl -G -d @file https://a.example
curl -G --data-urlencode q@file https://a.example
curl -sK x https://a.example
curl -x http://proxy.example -d a=1 http://localhost/
curl --proxy http://proxy.example -d a=1 http://localhost/
curl -xhttp://proxy.example -d a=1 http://localhost/
curl --socks5 proxy.example -d a=1 http://localhost/
curl --connect-to ::a.example:80 -d a=1 http://localhost/
curl --resolve localhost:80:10.1.1.1 -d a=1 http://localhost/
http_proxy=http://proxy.example curl -d a=1 http://localhost/
curl -d a=1 http://localhost/ https://a.example
curl -d a=1 http://localhost/ --url https://a.example
curl -d a=1 http://localhost/ --url=https://a.example
wget --method=GET --body-file=x https://a.example
http GET https://a.example a=1
npm --otp 123456 publish
npm --unknown x publish
npm --silent --otp 123456 publish
npm --silent --unknown a --other b publish
mattermost --a x --b y send town hello
git push --push-opt --dry-run origin main
git push --dry-run -qo x origin main
gh release create v1 --notes --version
curl -G -F a=@b https://a.example
curl -G -T b https://a.example
curl -G --dat @b https://a.example
curl -G --data-url a@b https://a.example
curl --conf x https://a.example
curl --prox http://proxy.example -d a=1 http://localhost/
http GET https://a.example @file
http GET https://a.example a.b=1
http GET https://a.example q==@file
http GET https://a.example X:@file
mattermost --unknown x send town hello
""".strip().split("\n")

PASS = r"""
git push --dry-run origin main
git push -n origin main
git push --no-dry-run --dry-run origin main
git push --help
git push origin -h
gh pr comment --help
gh pr comment 5 --help
gh pr merge -h
gh pr --help
gh --help
gh -R a/b pr view 3
gh pr -R a/b list
gh pr --repo a/b list --search merge
gh pr --repo=a/b view 3
gh status --org x
gh search prs --state open x
gh api -i repos/a/b
gh api --paginate --slurp repos/a/b/issues --jq '.[].title'
gh api -q .name repos/a/b
gh api --cache 1h -H 'Accept: x' repos/a/b
gh api -X GET search/issues -f q=x
gh api -iXGET search/issues -fq=x
gh api graphql --paginate -f query='query { viewer { login } }' -F n=5
glab mr --repo a/b list
curl -X GET https://a.example
curl -XGET -H 'Content-Type: x' https://a.example
curl -G -d q=x https://a.example
curl -G --data-urlencode 'q=a b' https://a.example
curl -sSfLo x https://a.example
curl -x http://proxy.example https://a.example
curl -x http://localhost:8888 -d a=1 http://localhost/
curl -d a=1 http://localhost/ -o x -w '%{http_code}'
curl --resolve a.test:443:127.0.0.1 -d a=1 https://a.test/
curl --request GET --url https://a.example
http GET https://a.example q==x
npm --prefix x run build
npm --silent test
npm --if-present run build
http GET https://a.example Accept:x
curl --compressed --fail --silent https://a.example
gh --version
mattermost --json read town
""".strip().split("\n")


class Options(Hooked):
    def test_cloud_operation_only(self): self.check(CLOUD_HOLD, CLOUD_PASS)
    def test_options(self): self.check(HOLD, PASS)

    def test_dry_run_of_a_worker(self):
        self.check(["git push --dry-run --no-dry-run origin feature/a:main"], ["git push --dry-run origin feature/a:main", "git push origin feature/a"], cwd=self.tree, session="s1")


if __name__ == "__main__":
    unittest.main()
