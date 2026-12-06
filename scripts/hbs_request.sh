#!/usr/bin/env bash
# Request one e-mailed HBS Mark Monthly Scaling History report.
# Usage: hbs_request.sh <label> <from YYYYMM> <to YYYYMM> <scope: tsa:NN|dist:CODE|bc> <product code or ""> <billing idx 0..3 list e.g. "2" or "0 1 2 3"> <grouping> <email>
# Optional env: HBS_VALUE=1 adds Value ($) detail lines; HBS_SPGR=none|species|grades|speciesgrade|product|speciesproduct (default none).
set -euo pipefail
label=$1; from=$2; to=$3; scope=$4; prod=$5; bills=$6; grp=$7; email=$8
B=https://a100.gov.bc.ca; P1="$B/pub/hbs/opq/ftas/invoiceSummary.do?actionType=P400&radSelectedReport=scaling"
tmpd=$(mktemp -d); jar=$tmpd/jar; trap 'rm -rf "$tmpd"' EXIT; cd "$tmpd"
curl -sL -m 60 -c $jar -b $jar "$P1" -o /dev/null
dist=""
if [[ $scope == tsa:* ]]; then sc="radLicenceMark=mgmtUnitType&chcTenure=&mgmtUnitType=U&mgmtUnitNo=${scope#tsa:}";
elif [[ $scope == dist:* ]]; then dist=${scope#dist:}; sc="radLicenceMark=tenure&chcTenure=&mgmtUnitType=&mgmtUnitNo=";
else sc="radLicenceMark=tenure&chcTenure=&mgmtUnitType=&mgmtUnitNo="; fi
bt=""; for b in $bills; do bt="$bt&chcBillingType%5B$b%5D=on"; done
pe=$(python3 -I -c 'import sys,urllib.parse;print(urllib.parse.quote(sys.argv[1]))' "$prod")
curl -sL -m 120 -c $jar -b $jar -e "$P1" -X POST "$B/pub/hbs/opq/ftas/invoiceSummary.do" \
  --data "chcBillingDateFromDate=$from&chcBillingDateToDate=$to&chcDistrict=$dist&txtClient=&txtLocation=&$sc&txtLicence=&txtInput1=&radRegionMark=chcDistrictScaled&chcDistrictScaled=&scaleSite=&chcSpecies=&chcProduct=$pe&chcGrade=$bt&actionType=Configure+PDF+Report&pageName=P431" -o /dev/null
curl -sL -m 120 -c $jar -b $jar -e "$B/pub/hbs/opq/ftas/invoiceSummary.do" \
  "$B/pub/hbs/opq/ftas/invoiceSummary.do?row=0&pageName=secondPage&radGroupingLevel=$grp&chkVolume=on$([ "${HBS_VALUE:-0}" = 1 ] && echo "&chkValue=on")&radSpeciesGrade=${HBS_SPGR:-none}&actionType=Send+PDF+Report" -o p493.html
grep -q emailReportForm p493.html || { echo "$label: did not reach email page"; python3 -I -c "
import re;t=open('p493.html',encoding='latin-1').read();s=re.sub(r'<[^>]+>',' ',t);s=re.sub(r'\s+',' ',s);i=s.find('Validation');print(s[i:i+400] if i>=0 else s[:300])"; exit 1; }
curl -sL -m 120 -c $jar -b $jar -e "$B/pub/hbs/opq/ftas/invoiceSummary.do" -X POST "$B/pub/hbs/opq/emailReport.do" \
  --data-urlencode "emailAddress=$email" --data-urlencode "confirmEmailAddress=$email" --data "actionType=Submit" -o done.html
python3 -I - "$label" <<'PY'
import re,sys
t=open('done.html',encoding='latin-1').read();s=re.sub(r'<[^>]+>',' ',t);s=s.replace('&nbsp;',' ');s=re.sub(r'\s+',' ',s)
m=re.search(r'Request Number:\s*(\d+)',s); f=re.search(r'Scaling Date:.*?Species,Product,Grade Grouping: \w+',s)
print(sys.argv[1], '-> request', m.group(1) if m else 'NOT FOUND'); print('  ', (f.group(0) if f else s[:300]).replace('&nbsp;',''))
PY
