# 클라우드 방어 학습 환경 추가 조사

- 조사일: 2026-12-01, 한국 시간 기준
- 목적: 취약한 클라우드 설정을 학습자가 수정하고 방어 결과를 검증받는 교육용 오픈소스의 유사 사례와 차별화 가능성 검토
- 방법: 운영사·개발자의 공식 문서, 공식 GitHub 저장소, 공개 실습 설명 확인
- 범위: 방어 교육 및 실습 환경 관련 사례 11개, 공격 교육 참고 사례 1개, 검증 도구 후보 1개. 공개 문서와 저장소 기록을 확인함

## 1. 결론과 기존 조사 수정

**방어 교육, 공개 실습 환경, 수정 결과 채점은 이미 존재한다.** 따라서 프로젝트의 가치는 개별 기능의 최초 구현보다, 공개 시나리오와 검증을 어떤 형태로 결합하고 학습 경험을 개선하는지로 설명해야 한다.

1. **OWASP EKS Goat**는 공격과 방어를 함께 다루는 공개 실습이다. 다만 상세 문서에서 일부 강화 기능을 향후 확장으로 구분한다. 소개 페이지에 나온 모든 기능을 완성된 실습으로 계산하면 안 된다. [공식 소개](https://owasp.org/projects/eks-goat), [실제 방어 장](https://eksgoat.peachycloudsecurity.com/basics/defensive_security_in_eks)
2. **CNAPPgoat**는 방어자와 침투 테스터를 위한 멀티클라우드 환경을 명시한다. 공격용 도구로만 분류하는 것은 부정확하다. [개발자 저장소](https://github.com/tenable/cnappgoat)
3. **SecureFlag**의 일반 Labs 문서는 취약점 수정 여부와 정상 기능 손상을 구분해서 알려준다고 명시한다. 정상 기능 검증 자체를 새로운 개념으로 주장할 수 없다. 다만 이 기능이 클라우드 실습 각각에 어떻게 적용되는지는 추가 확인이 필요하다. [Labs 문서](https://helpcenter.secureflag.com/portal/en/kb/articles/labs)
4. **Google GSP322**에는 방화벽 강화와 필요한 HTTP·SSH 접속 유지가 함께 요구되고 자동 채점이 있다. 설정값 점검과 별도로 실제 공격을 재현하는지는 공개되지 않았다. [공식 실습](https://www.skills.google/focuses/12068?parent=catalog&qlcampaign=yt18-ml-2600)
5. **AWS Jam Journeys는 2026-06-30 종료** 공지가 있다. 팀 기반 Jam Events는 영향받지 않는다. 이전 대화의 개인용 Jam Journey 이용 안내는 이 공지로 정정한다. [AWS 공식 변경 안내](https://aws.amazon.com/blogs/training-and-certification/role-based-jam-journeys/)

**이번에 읽은 공개 자료에서는, 수정 후 공격 차단·정상 업무 기능·환경 무결성을 함께 판정하는 범용 오픈소스 교육 채점기를 특정하지 못했다. 이는 기능이 없다는 증명이나 시장 전체의 부재를 뜻하지 않는다.**

## 2. 비교 기준

| 기준 | 이번 조사에서 뜻하는 것 |
|---|---|
| 취약 환경 제공 | 학습자가 다룰 취약한 리소스 또는 IaC가 제공되는가 |
| 직접 방어 조치 | 학습자가 권한·네트워크·저장소 정책 등을 직접 수정하는가 |
| 설정 검증 | 설정 API나 정적 검사로 요구사항 충족을 확인하는가 |
| 공격 차단 검증 | 학습자 수정 후, 정의된 공격 행위를 실행해 실패를 확인하는가 |
| 정상 기능 검증 | 필요한 사용자·서비스의 실제 정상 동작을 별도로 확인하는가 |
| 학습 채점 | 완료 판정·점수·힌트·실패 피드백이 교육 흐름에 통합돼 있는가 |
| 공개·재현 | 시나리오와 검증 코드를 독립적으로 배포하고 검토할 수 있는가 |

표의 **미확인**은 읽은 자료에서 확인하지 못했다는 뜻이다. **없음**으로 해석하지 않는다. 스캐너 점수는 교육 채점과, 공격 이벤트 탐지는 공격 차단과 구분한다.

## 3. 방어 교육 및 실습 환경 비교

| 사례 | 직접 방어 조치의 근거 | 공개된 검증·학습 방식 | 공격 차단 + 정상 기능 공동 판정 | 공개 범위·비용 구조 |
|---|---|---|---|---|
| [OWASP EKS Goat](https://owasp.org/projects/eks-goat) | 공격 이후 방어 교육 표방. 실제 가이드는 GuardDuty 탐지 실습 확인 | 스캔·탐지 확인, 단계별 가이드 | 자동 공동 판정 미확인. 일부 강화 항목은 향후 확장 | 공개 저장소·문서, AWS 비용 별도 |
| [OWASP GKE Goat](https://github.com/OWASP/www-project-gke-goat/blob/main/README.md) | 설정 오류 수정·강화 교육을 명시 | 공격 체인·방어 역량 학습 표방 | 미확인. 설치 안내는 준비 중이라고 표시 | 공개 소개·저장소, 실행 완성도 추가 검토 |
| [CNAPPgoat](https://github.com/tenable/cnappgoat) | 방어자 연습 및 취약점 예방·탐지 평가 목적 명시 | 모듈형 취약 리소스 배포·삭제 | 교육용 자동 공동 판정 미확인 | 오픈소스, AWS·Azure·GCP 비용 별도 |
| [TerraGoat](https://github.com/bridgecrewio/terragoat) | 보안 설정과 예방 전략 연습을 위한 Terraform | Checkov 등 정책·정적 검사 도구와 조합 | 미확인 | 오픈소스, 배포 시 클라우드 비용 별도 |
| [Sadcloud](https://github.com/nccgroup/sadcloud) | 교육·보안 도구 평가용 취약 AWS 환경 | 설정 오류 생성, 외부 도구 평가 기반 | 미확인 | 오픈소스, AWS 비용 별도 |
| [flAWS 2 Defender](https://summitroute.com/blog/2018/12/07/flaws2/) | 방어자 관점 로그 분석·계정 평가 | 같은 환경을 공격자·방어자 트랙에서 학습 | 설정 수정·공동 판정 미확인 | 공개 교육 챌린지. 전체 자체 호스팅 소스 여부 미확인 |
| [Microsoft Defender for Cloud Labs](https://github.com/Azure/Microsoft-Defender-for-Cloud/blob/main/Labs/ReadMe.md) | 정책 deny, JIT, 권고 자동화 등 실습 | 제품의 정책·권고·보안 상태와 가이드 | 교육 채점기로서 공동 판정 미확인 | 공개 실습 자료, 실제 Azure·Defender 이용 조건 별도 |
| [Google GSP322](https://www.skills.google/focuses/12068?parent=catalog&qlcampaign=yt18-ml-2600) | 과도한 방화벽 제거, 관리 경로 제한, HTTP 유지 | 과제별 자동 채점·진행 확인 | 접속 요구사항은 확인. 공격 재현·검사 내부 구현 미확인 | 임시 GCP 환경 제공, 크레딧·구독 기반 |
| [SecureFlag Cloud Labs](https://www.secureflag.com/labs/) | IaC 설정 수정 교육. 현행 카탈로그는 실제 AWS·Azure·GCP 계정을 사용하는 실습을 안내 | 일반 Labs는 취약 상태·기능 손상 피드백 제공 | 일반 기능 검증은 확인. Cloud Lab별 공동 판정 범위 미확인 | 상용, 체험·연간 구독 |
| [Cybr YES3 실습](https://cybr.com/hands-on-labs/lab/securing-s3-against-ransomware-with-yes3/) | S3 공개 접근·정책·버전 관리 등 직접 수정 | YES3 스캔 → 수정 → 후속 스캔 | 실제 랜섬웨어 재현·정상 앱 기능 검증 미확인 | 해당 실습은 무료 계정 이용 표시 |
| [AWS Jam Events](https://aws.amazon.com/blogs/training-and-certification/role-based-jam-journeys/) | 보안 챌린지에서 설정 오류·침해 자격 증명 등 조치 | 목표 검증, 점수, 힌트. 검사 방식 여러 종류 | 챌린지별 미확인 | 팀 행사·교육 경로. 개인 Journeys 종료와 구분 |

**공격 교육 참고 사례.** CloudGoat는 학습자가 공격자 역할로 취약점을 찾아 시나리오 목표를 달성하는 CTF형 실습이다. Cloud Defense Lab에서는 독립 시나리오를 구성하고 실습 환경을 배포·초기화·정리하는 방식의 참고 사례로 삼는다. 방어 과제와 수정 결과를 평가하는 방식은 Google GSP322·SecureFlag·Cybr 등을 중심으로 비교한다. [CloudGoat 공식 README](https://github.com/RhinoSecurityLabs/cloudgoat)

## 4. 우선 비교 대상 심층 메모

### 4.1 OWASP EKS Goat: 공개 방어 실습의 직접 비교 대상

**확인:** 공식 소개는 IAM·IRSA·ECR·RBAC 등의 공격과 방어를 함께 다룬다. 저장소에는 환경 배포·삭제 스크립트와 실습 리소스가 있다. 따라서 방어 학습용 공개 환경이 없다는 주장의 반례다. [OWASP 소개](https://owasp.org/projects/eks-goat), [실습 코드](https://github.com/OWASP/www-project-eks-goat/tree/main/eks)

**상세 문서에서 좁혀진 범위:** 방어 장은 GuardDuty 실습을 안내하지만, Tetragon·Pod Security Context·Kyverno/CEL 항목은 현재 실습 밖의 향후 확장으로 표시한다. GuardDuty 실습은 탐지 기능 활성화, 의심 Pod 실행, Findings 확인을 안내한다. 이것은 학습자가 만든 방어 설정으로 공격을 차단하는 자동 채점과 동일하지 않다. [방어 장](https://eksgoat.peachycloudsecurity.com/basics/defensive_security_in_eks), [GuardDuty 실습](https://eksgoat.peachycloudsecurity.com/basics/aws_guardduty)

**우리 프로젝트에 주는 의미:** 공격 설명과 방어 해설만 제공해서는 차이가 작다. 수정 결과를 공격자·정상 사용자 관점에서 재현하고 판정하는 체계가 비교 항목이다. 이는 기획상 추론이며, 실제 기능 우위가 입증된 것은 아니다.

### 4.2 CNAPPgoat: 환경 배포 부분을 비교할 대상

**확인:** Go와 Pulumi 기반으로 취약한 리소스를 모듈별로 배포한다. AWS·Azure·GCP를 지원한다고 명시하며, 방어자와 침투 테스터 양쪽을 대상으로 한다. CLI의 주요 동작은 목록·설명·배포·삭제다. [README](https://github.com/tenable/cnappgoat)

**코드에서 확인:** `scenario.go`는 클라우드·모듈·시나리오 식별자와 배포 상태를 표현한다. 이 파일만으로 학습자 채점기의 부재를 확정할 수는 없지만, 환경 수명주기 모델을 참고할 수 있다. [시나리오 구조](https://github.com/tenable/cnappgoat/blob/main/scenario.go)

**시사점:** 멀티클라우드 취약 환경 생성 자체는 기존 구현이 있다. 프로젝트 범위를 좁히려면 클라우드 개수보다 방어 결과 판정의 품질에 우선순위를 둘 수 있다. 아직 특정 기반 도구 채택은 결정하지 않았다.

### 4.3 SecureFlag: 수정과 기능 유지 검증을 함께 비교할 대상

**확인:** 기존 AWS 실습 소개는 실제 계정, Terraform 편집기와 터미널, 취약 IaC 수정 과정을 설명한다. 현재 Labs 카탈로그는 AWS·Azure·GCP와 Terraform·CloudFormation·Bicep·ARM 템플릿을 소개한다. 일반 Labs 문서는 시나리오·준비·공격·수정 단계와 함께 수정 실패와 기능 손상을 구분하는 피드백을 명시한다. [AWS Terraform 실습 소개](https://blog.secureflag.com/2023/03/09/secure-your-infrastructure-as-code-with-secureflag-hands-on-terraform-cloud-labs/), [현재 Labs 카탈로그](https://www.secureflag.com/labs/), [일반 Labs 문서](https://helpcenter.secureflag.com/portal/en/kb/articles/labs)

**아직 모르는 것:** 각 Cloud Lab의 검사가 정적 분석인지 API 설정 검사인지, 실제 공격을 재실행하는지, 정상 기능의 범위가 무엇인지, 다른 유효한 방어 방법도 인정하는지.

**시사점:** 기능 유지 검증을 시장 최초라고 주장할 수 없다. 공개·자체 호스팅 가능한 채점 코드, 판정 증거, 교육자가 시나리오를 추가하는 방법을 차별화 가설로 검토할 수 있다.

### 4.4 Google GSP322: 구체적인 채점 요구사항의 비교 대상

**확인:** 과도한 방화벽 규칙 제거, 외부 IP 없는 bastion, IAP 경유 관리 접속, bastion을 통한 대상 서버 SSH, 외부 HTTP 서비스 유지가 요구된다. 자동 채점과 접속 과제의 체크포인트가 공개돼 있다. 과도한 권한은 정답으로 인정하지 않는다고 명시한다. [실습 요구사항](https://www.skills.google/focuses/12068?parent=catalog&qlcampaign=yt18-ml-2600)

**해석의 한계:** 정상 접속을 과제로 요구한다는 사실과, 플랫폼이 모든 경로를 실제 네트워크 트래픽으로 검사한다는 사실은 다르다. 공개 페이지로 내부 검증 구현을 확정하지 않는다.

**시사점:** 모든 통신을 차단하는 식의 잘못된 방어를 배제하는 요구사항은 이미 있다. 우리는 다른 정책 구성이 동일한 보안·업무 조건을 만족해도 통과하는지까지 비교해야 한다.

### 4.5 AWS Jam: 검증 설계 참고와 현재 이용 경로 정정

**검증 설계:** AWS 공식 설명은 Lambda 검사, 입력을 받는 Lambda 검사, 실행 인스턴스별 동적 답, 전역 정적 답의 네 방식을 소개한다. 계정 설정을 조회하는 Lambda 예제와 변경 이벤트·주기적 검사 방식도 공개한다. 자동 검증 설계 자체는 새롭지 않다. [AWS 검증 설명](https://aws.amazon.com/blogs/training-and-certification/gamify-your-cloud-journey-how-aws-jams-are-created-and-why-they-matter/)

**현재 상태:** 2025년 작성된 Journeys 소개 글 상단에 2026-06-30 종료 안내가 추가돼 있다. 기존 본문과 일부 다른 AWS 페이지는 개인 Journeys를 계속 언급하므로 종료 공지를 우선 반영했다. 팀 Jam Events와 강사 주도 bolt-on Jam의 챌린지 콘텐츠는 유지된다고 명시한다. [변경 공지](https://aws.amazon.com/blogs/training-and-certification/role-based-jam-journeys/)

### 4.6 저장소와 공개 실습 갱신 상태

2026-12-01 재확인. GitHub 날짜는 기본 브랜치의 마지막 커밋 시각을 한국 시간으로 환산했다. Microsoft는 이 조사와 관련된 `Labs` 디렉터리 기준이다.

| 사례 | 마지막 커밋 | 커밋 내용 | 근거 |
|---|---|---|---|
| CloudGoat | 2026-11-20 | Bedrock Agents 이용 조건 문서 갱신 | [커밋](https://github.com/RhinoSecurityLabs/cloudgoat/commit/8b0895b6e849f9c6cd8fa30e885bc81927b1d5cc) |
| OWASP EKS Goat | 2026-09-30 | 실습 준비 스크립트 정비 | [커밋](https://github.com/OWASP/www-project-eks-goat/commit/14265616dc6cdf6b250ff25de2dcb2a8befd8cf0), [직전 변경](https://github.com/OWASP/www-project-eks-goat/commit/2b013e5536ce74a95be3948c61a07dc7eb86df5d) |
| Microsoft Defender for Cloud Labs | 2026-06-17 | 실습 모듈 28 이름 변경 | [커밋](https://github.com/Azure/Microsoft-Defender-for-Cloud/commit/38cbe6110b288c6b94b6d53485aadd2cecd0565b) |
| OWASP GKE Goat | 2026-01-22 | README 갱신 | [커밋](https://github.com/OWASP/www-project-gke-goat/commit/d9d7a4762103fe82f454be077fa480a343ce2aa9) |
| CNAPPgoat | 2024-02-18 | 리소스 정리 동작 수정 병합. 별도 시나리오 저장소는 2024-09-26에 AMI 관련 수정 병합 | [CLI 커밋](https://github.com/tenable/cnappgoat/commit/f4f06c75d0f9157f0e1b4f0d51305f24d5788766), [시나리오 커밋](https://github.com/tenable/cnappgoat-scenarios/commit/c98acdac710f03726e14ac1014c14bf5086659e0) |
| TerraGoat | 2023-04-27 | 자동 태그 갱신. 같은 날 설정 변경 커밋 확인 | [커밋](https://github.com/bridgecrewio/terragoat/commit/729f8da62c6a85ce4af5ad3d123de97776d954c4), [직전 변경](https://github.com/bridgecrewio/terragoat/commit/e6d83b21346fe85d4fe28b16c0b2f1e0662eb1d7) |
| Sadcloud | 2021-07-09 | Terraform에서 폐기 예정인 함수 사용을 제거하는 수정 병합 | [커밋](https://github.com/nccgroup/sadcloud/commit/f538652921a7f3e8e25c0afaecad2d4382f8b21e) |
| Stratus Red Team | 2026-11-24 | AWS Lambda 관련 동작 안정성 개선 병합 | [커밋](https://github.com/DataDog/stratus-red-team/commit/2e8d01329f7a7492e8e6c46737a7548730758bfd) |

- **Google GSP322** 공식 페이지에서 확인한 최신 매뉴얼 수정·테스트 표기는 2026-09-30이다. [실습 매뉴얼](https://www.skills.google/focuses/12068?parent=catalog&qlcampaign=yt18-ml-2600)
- **Cybr**의 현재 S3 카탈로그는 YES3 방어 실습을 무료로 표시한다. [Cybr S3 카탈로그](https://cybr.com/hands-on-labs/s3/)
- **SecureFlag**는 현재 카탈로그에서 AWS·Azure·GCP 실습을 안내한다. 개별 실습의 최근 수정일과 채점 구현은 공개 자료에서 확인하지 못했다. [SecureFlag Labs 카탈로그](https://www.secureflag.com/labs/)

CloudGoat와 EKS Goat에는 최근 저장소 변경이 있다. CNAPPgoat·TerraGoat·Sadcloud의 예시를 참고할 때는 해당 설정이 현재도 적용되는지 클라우드 공식 문서와 대조한다. 커밋 기록과 공개 카탈로그로 갱신 상태를 확인했으며, 이번에 실습을 직접 실행한 기록은 없다.

## 5. 무료·유료 및 실제 이용 비용 재확인

가격은 조사일 공개 USD 표시 기준이다. 세금·결제 지역·할인 조건은 비교하지 않았으며, 전체 카탈로그 가격과 원하는 Cloud Lab의 포함 여부는 별개다.

| 대상 | 확인한 무료 범위 | 유료·부대비용 | 근거 |
|---|---|---|---|
| Google Skills | Starter 월 35 무료 크레딧, 제한된 실습 | Pro 월 $29. GSP322 실행 시 요구 크레딧은 별도 확인 필요 | [요금](https://www.skills.google/subscriptions) |
| SecureFlag | 개인 플랜 7일 체험 표시 | 개인 Training $450, 연간 사용자별 청구. 원하는 Cloud Lab의 개인 플랜 포함 여부 미확인 | [요금 및 청구 FAQ](https://www.secureflag.com/pricing/) |
| Cybr | YES3 S3 실습은 무료 계정 실행 표시 | 일반 멤버십 월 $20 또는 연 $200 | [실습](https://cybr.com/hands-on-labs/lab/securing-s3-against-ransomware-with-yes3/), [요금](https://cybr.com/pricing/) |
| AWS Jam | 상시 무료 개인 보안 Journey 경로로 안내하면 안 됨 | 팀 이벤트·교육 제공 경로 조건 확인 필요. Journeys 종료 | [현행 변경 공지](https://aws.amazon.com/blogs/training-and-certification/role-based-jam-journeys/) |
| EKS Goat·TerraGoat·Sadcloud·CNAPPgoat·CloudGoat | 공개 자료·코드 접근 | 자체 계정 리소스·트래픽·로그 등의 사용료. 무료 코드와 무료 실행은 구분 | 각 공식 저장소의 설치·배포 설명 |
| Microsoft Defender for Cloud Labs | 공개 실습 자료 | 구독·리소스·Defender 플랜별 조건. 과거 체험 안내를 현재 무조건 무료로 해석하지 않음 | [실습 안내](https://github.com/Azure/Microsoft-Defender-for-Cloud/blob/main/Labs/ReadMe.md) |

Immersive와 Wiz는 이전 조사 후보로 남겨둔다. 이번에는 더 직접적인 설정 수정·채점 사례에 집중했으며, 두 업체의 현행 요금이나 상시 이용 가능성을 다시 확인하지 않았다.

## 6. 구현 참고 도구: Stratus Red Team

Stratus Red Team은 클라우드 공격 기법을 실행해 탐지 규칙을 검증하는 도구다. 공식 문서는 실행 전 준비와 이후 정리를 포함한 사용 흐름을 제공한다. 완성된 방어 교육 채점기로 분류하지 않는다. [공식 목적](https://stratus-red-team.cloud/), [사용 가이드](https://stratus-red-team.cloud/user-guide/getting-started/)

**기획상 활용 후보:** 공격 재현 코드의 구조와 분류를 참고하되, 학습자 수정 상태에 재적용할 때 취약한 환경을 다시 만들어버리지 않는지, 공격 실패가 방어 효과 때문인지, 정상 업무를 별도로 확인할 수 있는지를 검토한다. 아직 통합 가능성을 테스트하지 않았다.

## 7. 차별화 가설과 필요한 증거

다음은 조사 결과를 바탕으로 한 제안이다. 확인된 시장 공백이나 확정 요구사항이 아니다.

| 가설 | 기존 사례와 겹치는 부분 | 우리가 입증해야 하는 부분 |
|---|---|---|
| 공격 차단과 정상 업무를 동시에 검증 | SecureFlag 일반 기능 검증, GSP322 접속 요구사항 | 실제 공격 요청·업무 요청의 결과와 판정 증거를 공개된 검사 코드로 재현 |
| 여러 유효한 방어 방법을 인정 | AWS Jam의 열린 문제 해결 방식 | IAM 수정·리소스 정책·네트워크 변경 등 서로 다른 해법에 대한 동일 결과 판정 |
| 공개 시나리오와 공개 채점기를 함께 제공 | 여러 Goat 환경의 공개 코드 | 새 시나리오 작성자가 배포·검사·해설을 독립적으로 추가하고 검증 |
| 실패 이유를 학습에 활용 | SecureFlag 실패 피드백, Jam 힌트 | 권한 과도 축소·서비스 중단·보안 미해결·검사 오류를 구분하는 피드백 |
| 실습 환경 삭제를 정답으로 오인하지 않음 | 환경 삭제·초기화 기능은 기존 도구에도 있음 | 서비스·리소스 존재 여부를 검사하고, 검사기 손상이나 자격 증명 오류를 성공과 구분 |

발표용으로는 다음 정도의 표현이 현재 근거와 맞는다.

> 기존의 클라우드 방어 교육과 취약 환경 프로젝트를 비교하여, 학습자가 적용한 수정의 공격 차단 효과와 정상 서비스 유지 여부를 함께 재현·검증할 수 있는 오픈소스 실습 환경을 검토한다.

`국내 최초`, `세계 최초`, `방어 학습 오픈소스가 전무하다`는 표현을 뒷받침할 조사 근거는 확보하지 못했다.

## 8. 다음 검증에 사용할 실습 후보

아래는 향후 실험 후보이며 이번 조사에서 구현·배포하지 않았다. 각 과제는 공격이 성공하는 초기 상태와 업무가 작동하는 초기 상태를 먼저 재현해야 한다.

| 후보 | 막아야 할 행위 | 유지해야 할 업무 | 검사할 잘못된 수정 | 조사 후 판단 |
|---|---|---|---|---|
| S3 최소 권한 | 지정한 비인가 주체의 민감 객체 읽기 | 정상 앱 역할의 지정 객체 읽기·쓰기 | 버킷 삭제, 전면 Deny, 모든 정상 권한 제거 | 첫 비교 실험 후보. 단순 공개 접근 차단만으로 구성하면 Cybr와 차이가 작음 |
| IAM 역할·위임 권한 | 정해진 낮은 권한 주체의 비인가 역할 사용·권한 확대 | 정상 배포 주체의 정해진 배포 작업 | 역할 삭제, 배포 자체 금지 | 방어 해법 다양성을 보여주기 좋으나 정상 업무 정의가 필요 |
| 네트워크 접근 제한 | 허용되지 않은 출발점의 관리 접속 | 필요한 웹 접속과 승인 관리 경로 | 보안 그룹 전면 차단, 인스턴스 중지 | GSP322와 직접 비교할 수 있으나 환경·비용 부담을 먼저 측정 |

정답 판정의 최소 조건 제안:

```text
통과 = 검사 환경 정상
    AND 필요한 리소스·서비스 존재
    AND 정의된 공격이 기대한 보안 사유로 실패
    AND 정의된 정상 업무 성공
```

타임아웃·인증 만료·DNS 실패·검사 권한 부족은 곧바로 공격 차단 성공으로 보지 않는다. 정의한 공격 집합이 실패했다는 결과를 모든 공격이 불가능하다는 뜻으로 확장하지 않는다. 이 항목들은 향후 채점기 설계 시 검증해야 할 조건이다.

## 9. 남은 불확실성과 후속 조사 순서

1. **SecureFlag·GSP322 직접 체험:** 수정 성공, 일부 미해결, 서비스 중단, 다른 유효한 해법을 각각 넣어 피드백과 판정을 비교한다. 계정·유료 접근 조건을 먼저 확인해야 한다.
2. **EKS Goat 문서와 코드 대조 확대:** 실제 제공되는 방어 실습과 향후 계획을 구분한다. 현재 조사에서는 전체 코드 감사나 실행 호환성 검증까지 하지 않았다.
3. **자체 시나리오의 검증 가능성 확인:** 공개 사례 한 건에서 방어 목표를 도출하고, 직접 설계한 환경에서 정상 업무와 차단 대상의 기대 결과를 정의한다.
4. **교육 수요 조사:** 초급 클라우드 운영자·보안 학습자가 설정 수정에서 겪는 어려움, 피드백 필요성, 허용 비용을 확인한다. 이번 기술 조사만으로 수요나 사업성을 입증할 수 없다.
5. **시나리오 출처 기록:** 원문에서 확인한 사실과 실습을 위해 설계한 업무를 구분해 기록한다. 환경 정의와 검증기는 이 프로젝트의 명세를 바탕으로 직접 작성한다.

## 10. 출처·확인 범위 기록

모든 링크의 확인일은 2026-12-01이다. 검색 결과만으로 채택한 기능은 비교표에 넣지 않았으며, 아래 본문 또는 저장소 내용을 확인했다.

| ID | 1차 출처 | 이번에 확인한 내용 |
|---|---|---|
| S01 | [OWASP EKS Goat 소개](https://owasp.org/projects/eks-goat) | 공격·방어 교육 목적, 방어 항목 소개 |
| S02 | [EKS Goat 저장소](https://github.com/OWASP/www-project-eks-goat) | 실습 리소스·수명주기, 공개 가이드. 저장소 GPL-3.0 표시와 별도 Usage Rights 문구가 함께 있어 실제 재사용 시 확인 필요 |
| S03 | [EKS 방어 장](https://eksgoat.peachycloudsecurity.com/basics/defensive_security_in_eks) | GuardDuty와 향후 확장 항목 구분 |
| S04 | [EKS GuardDuty 실습](https://eksgoat.peachycloudsecurity.com/basics/aws_guardduty) | 탐지 활성화·의심 Pod·Findings 확인 |
| S05 | [GKE Goat README](https://github.com/OWASP/www-project-gke-goat/blob/main/README.md) | 방어·강화 목적, 설치 가이드 준비 중 표시 |
| S06 | [CNAPPgoat README](https://github.com/tenable/cnappgoat) | 방어자 대상, Go·Pulumi, 멀티클라우드·모듈형 배포 |
| S07 | [CNAPPgoat scenario.go](https://github.com/tenable/cnappgoat/blob/main/scenario.go) | 시나리오 메타데이터·배포 상태 구조 |
| S08 | [TerraGoat](https://github.com/bridgecrewio/terragoat) | 취약 Terraform 교육·정책 검사 활용 |
| S09 | [Sadcloud](https://github.com/nccgroup/sadcloud) | 취약 AWS 환경과 교육·보안 도구 평가 목적 |
| S10 | [CloudGoat](https://github.com/RhinoSecurityLabs/cloudgoat) | 공격자 목표·독립 시나리오·환경 관리 |
| S11 | [flAWS 2 제작자 소개](https://summitroute.com/blog/2018/12/07/flaws2/) | 공격자·방어자 트랙, 로그 분석·계정 평가 |
| S12 | [Microsoft Labs 목록](https://github.com/Azure/Microsoft-Defender-for-Cloud/blob/main/Labs/ReadMe.md) | 정책·JIT·권고 자동화·멀티클라우드 모듈 |
| S13 | [Google GSP322](https://www.skills.google/focuses/12068?parent=catalog&qlcampaign=yt18-ml-2600) | 자동 채점·HTTP·SSH·IAP 요구사항. 공식 페이지에서 매뉴얼 수정·테스트 날짜 2026-09-30 확인 |
| S14 | [Google 요금](https://www.skills.google/subscriptions) | Starter 35 크레딧, Pro 월 $29 |
| S15 | [SecureFlag Cloud Labs](https://blog.secureflag.com/2023/03/09/secure-your-infrastructure-as-code-with-secureflag-hands-on-terraform-cloud-labs/) | 실제 AWS 계정·Terraform 수정 교육. 2023년 소개이므로 현행 개별 실습 제공은 별도 확인 필요 |
| S16 | [SecureFlag Labs](https://helpcenter.secureflag.com/portal/en/kb/articles/labs) | 수정 실패·정상 기능 손상 피드백 |
| S17 | [SecureFlag 요금](https://www.secureflag.com/pricing/) | 개인 Training $450·7일 체험·연간 청구 FAQ |
| S18 | [Cybr YES3](https://cybr.com/hands-on-labs/lab/securing-s3-against-ransomware-with-yes3/) | S3 직접 조치·재스캔·무료 계정 표시 |
| S19 | [Cybr 요금](https://cybr.com/pricing/) | 월 $20·연 $200 |
| S20 | [AWS Jam 설계](https://aws.amazon.com/blogs/training-and-certification/gamify-your-cloud-journey-how-aws-jams-are-created-and-why-they-matter/) | Lambda·입력·동적·정적 검증. 2024년 글의 이용 안내는 현행 종료 공지와 구분 |
| S21 | [AWS Journeys 종료 공지](https://aws.amazon.com/blogs/training-and-certification/role-based-jam-journeys/) | 2026-06-30 Journeys 종료, Events 유지 |
| S22 | [Stratus 공식 문서](https://stratus-red-team.cloud/) | 공격 기법 실행을 통한 탐지 검증 목적 |
| S23 | [Stratus 시작 가이드](https://stratus-red-team.cloud/user-guide/getting-started/) | 준비·실행·정리 흐름과 연결 조건 |
| S24 | [SecureFlag Labs 카탈로그](https://www.secureflag.com/labs/) | 현행 공개 안내의 AWS·Azure·GCP 실습과 IaC 기술 |
| S25 | [Cybr S3 카탈로그](https://cybr.com/hands-on-labs/s3/) | YES3 방어 실습 무료 표시 |

가격·지원 서비스·실습 내용은 달라질 수 있다. 이번 비교는 실제 이용을 통한 성능·채점 정확도 평가가 아니라 공개 근거에 기반한 기능·범위 조사다.
