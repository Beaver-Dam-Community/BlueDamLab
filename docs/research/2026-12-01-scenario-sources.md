# 클라우드 방어 실습 시나리오를 위한 공개 자료

확인일은 2026년 12월 1일이다. 개인 프로젝트에서 첫 사례를 제작할 때는 **Datadog의 whoAMI 연구**, 실제 사고에서 업무 요구사항을 도출할 때는 **Wiz와 Microsoft가 각각 공개한 Azure Storage 사례**, 검사 코드를 설계할 때는 **Prowler와 AWS 서비스 문서**를 우선 참고한다. IAM 주제는 pathfinding.cloud에서 찾을 수 있다.

## 사례를 찾을 곳

| 출처 | 직접 확인한 자료 | 프로젝트에서의 쓰임 |
|---|---|---|
| **pathfinding.cloud** | AWS·GCP의 IAM 권한 상승 경로와 완화책을 분류한다. 저장소는 경로를 YAML 데이터로 관리한다. [사이트](https://pathfinding.cloud/) · [공식 저장소](https://github.com/DataDog/pathfinding.cloud) | 권한 관리까지 가능한 업무 역할처럼 학습자가 바로잡을 권한 문제를 고른다. 각 항목이 인용한 최초 연구와 적용 조건을 확인하고, 유지할 업무는 시나리오에서 정의한다. |
| **The Open Cloud Vulnerability & Security Issue Database** | 클라우드 제공사별 공개 보안 문제를 모으고 고객이 확인하거나 예방할 수 있는 조치를 기록한다. [검색 사이트](https://www.cloudvulndb.org/) · [데이터 저장소](https://github.com/wiz-sec/open-cvdb) | 폭넓게 사례를 찾을 때 쓴다. 후보를 고른 뒤 원 발표와 공급사 공지를 대조한다. 공급사가 이미 수정한 결함은 학습자가 바꿀 설정이나 검증할 결과가 남아 있는지부터 확인한다. |
| **Datadog Security Labs** | 2025년 whoAMI 연구는 EC2 서버 이미지(AMI)를 선택할 때 소유자 확인이 빠지는 문제를 다룬다. 발표 당시 AWS는 허가받은 연구자 외의 악용 증거를 발견하지 못했다고 밝혔다. [연구 원문과 AWS 답변](https://securitylabs.datadoghq.com/articles/whoami-a-cloud-image-name-confusion-attack/) | **공개 연구 기반 실습.** 소유자가 다른 가상 이미지 목록을 제공하고, 사용자가 고친 배포 설정이 승인한 소유자의 이미지를 고르는지 검사한다. |
| **Wiz Research와 Microsoft Security Response Center(MSRC)** | Wiz는 2023년 Azure Storage 공유 링크의 권한 범위가 지나치게 넓어 내부 자료가 노출된 사실을 발견했다. Microsoft는 해당 토큰의 폐기와 영향 범위를 확인했고 고객 데이터는 노출되지 않았다고 밝혔다. [Wiz 발견 보고](https://www.wiz.io/blog/38-terabytes-of-private-data-accidentally-exposed-by-microsoft-ai-researchers) · [Microsoft 조사·조치](https://www.microsoft.com/en-us/msrc/blog/2023/09/microsoft-mitigated-exposure-of-internal-information-in-a-storage-account-due-to-overly-permissive-sas-token/) | **공개 사고 기반 실습.** 외부에 약속한 파일은 계속 내려받을 수 있어야 한다. 인접한 내부 파일 읽기와 공유 파일 덮어쓰기는 차단돼야 한다. 저장소와 파일은 가상 자료로 구성한다. |
| **Google Cloud Threat Intelligence / Mandiant** | UNC5537 조사에서 피해를 본 Snowflake 고객 계정의 인증 및 네트워크 통제 공백을 설명한다. 조사 대상은 고객 인스턴스였다. [침해 대응팀 보고서](https://cloud.google.com/blog/topics/threat-intelligence/unc5537-snowflake-data-theft-extortion) | **사고 대응 자료.** 여러 피해 환경에서 관측한 공통 조건을 찾기 좋다. MFA가 빠진 대화형 로그인을 차단하면서 정상 분석가의 인증은 유지하는 과제로 각색할 수 있다. 실제 제품을 연동할 때는 현재 인증 요건을 대조한다. [Snowflake MFA 문서](https://docs.snowflake.com/en/user-guide/security-mfa) |
| **MITRE ATT&CK®** | T1078.004는 클라우드 계정 악용을 분류하고 완화책과 참고 문헌을 제공한다. [Cloud Accounts 항목](https://attack.mitre.org/techniques/T1078/004/) | 시나리오에 기법 식별자를 붙이거나 관련 사례를 찾는 데 쓴다. 사고 발생 여부와 해당 제품의 통과 조건은 각각 당사자 보고서와 제품 문서에서 확인한다. |

## 채점 기준을 정할 때 참고할 곳

| 출처 | 프로젝트에 적용할 때 |
|---|---|
| **AWS 공식 문서** | S3 정책 예시에는 특정 경로 읽기와 지정 위치에만 파일 쓰기가 각각 나온다. 첫 S3 과제의 직원·배치 역할에 대응한다. Security Hub의 S3.2·S3.3은 공개 읽기·쓰기 점검이므로, 같은 계정 안의 직원 권한은 별도 검사한다. [S3 정책 예시](https://docs.aws.amazon.com/AmazonS3/latest/userguide/example-policies-s3.html) · [Security Hub S3 검사 기준](https://docs.aws.amazon.com/securityhub/latest/userguide/s3-controls.html) |
| **Prowler Hub와 Prowler 소스** | S3 목록이 공개되는지 평가할 때 버킷 접근 제어 목록과 퍼블릭 액세스 차단 설정을 어떻게 함께 고려하는지 설명과 Python 구현을 대조할 수 있다. 설정 검사 작성에 참고하고, 업무 역할이 실제로 공지를 읽고 결과를 쓰는지는 시나리오 채점기로 확인한다. [검사 설명](https://hub.prowler.com/check/s3_bucket_public_list_acl) · [해당 검사 코드](https://github.com/prowler-cloud/prowler/blob/master/prowler/providers/aws/services/s3/s3_bucket_public_list_acl/s3_bucket_public_list_acl.py) |
| **GitHub Docs와 AWS IAM 문서** | GitHub Actions의 AWS 배포 권한을 저장소·브랜치 또는 환경에 한정하는 신뢰 조건을 확인할 수 있다. 승인된 배포 문맥과 다른 저장소 문맥을 가상 입력으로 만들어 판정을 비교하기 좋다. 저장소가 사용하는 식별자 형식과 브랜치·환경 방식 중 무엇을 가정했는지 기록한다. [GitHub OIDC 안내](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws) · [AWS IAM 신뢰 정책 안내](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_create_for-idp_oidc.html) |
| **Microsoft Learn** | Azure 공유 링크(SAS)의 대상 리소스, 권한, 유효 기간을 따로 설명한다. Wiz/MSRC 사례를 과제로 만들 때 같은 파일도 유효 시간 안과 밖에서 기대 결과가 달라지는 이유를 설명할 근거가 된다. [Azure Storage SAS 문서](https://learn.microsoft.com/en-us/azure/storage/common/storage-sas-overview) |

## 개인 프로젝트에서 먼저 만들 후보

아래 업무와 테스트 데이터는 각색안이다. 로컬 검사 결과에는 가상 데이터에서 관찰한 동작을 표시하고, 실제 계정에서 확인한 결과는 별도로 표시한다.

| 후보 | 거부·중단해야 하는 경우 | 계속 성공해야 하는 업무 | 선정 이유 |
|---|---|---|---|
| 1. AWS 배포 이미지 소유자 검증 | 이름이 같아도 미승인 소유자의 이미지는 제외하고, 승인된 후보가 0개면 선택을 중단한다. | 승인된 후보가 여럿이면 업무 규칙에 맞는 최신 이미지를 선택한다. | S3 기본 채점기 다음에 붙일 첫 공개 연구 사례다. 가상 목록만으로 오답과 정답이 갈리므로 계정 비용 없이 시작할 수 있다. |
| 2. Azure 파일 하나만 외부에 공유 | 인접한 내부 파일 읽기, 공유 파일 덮어쓰기, 기한이 지난 접근을 거부한다. | 약속한 파일은 유효 기간 안에 읽힌다. | 실제 사고를 발견자와 당사자 양쪽 자료로 설명할 수 있다. 로컬에서는 공유 범위와 시각을 평가하고 실제 토큰 동작은 Azure 통합 검사에서 확인한다. |
| 3. GitHub Actions 배포 권한 제한 | 다른 저장소나 승인되지 않은 브랜치의 배포 문맥을 거부한다. | 지정 저장소의 승인 브랜치에서 오는 배포는 허용한다. | 공식 설정 지침에서 도출한 문제다. 개인 저장소의 배포와 연결하기 쉽고, 가상 배포 문맥으로 신뢰 정책을 반복 검사할 수 있다. |

## 참고 자료에서 자체 시나리오로 옮기는 방법

공개 자료에서 가져올 것은 확인된 사실, 실패한 보안 통제, 방어 원리다. 시나리오 해설에는 해당 사실을 확인한 원문을 연결한다. 업무 상황과 가상 데이터는 직접 설계하고, 허용할 동작과 차단할 동작을 적은 뒤 그 명세에서 배포 코드와 채점 스크립트를 새로 작성한다.

예를 들어 whoAMI에서 참고할 점은 이미지 선택 시 소유자를 검증해야 한다는 것이다. 이 프로젝트에서는 가상의 공급자 두 곳과 승인 목록을 만들고, 승인된 이미지가 없는 경우까지 포함해 기대 결과와 검사 코드를 직접 작성한다.

이번 조사의 확인 범위는 공개 원문, 서비스 문서, 저장소의 검사 코드와 라이선스다. 구체적인 시나리오를 채택할 때는 출처·발표 시점·관측된 사실·실습용 가정을 함께 기록하고, 구현 버전에서 통과 조건을 테스트한다.
