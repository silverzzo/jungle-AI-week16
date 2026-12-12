---
title: free 후에 포인터를 NULL로 바꾸면 double free가 다 막히나요?
category: qna
author: jungler05
tags: C, 메모리, 포인터
created: 5 sun
---
`free(p); p = NULL;` 패턴을 쓰면 double free를 막을 수 있다고 배웠는데,
연결 리스트 과제에서 이렇게 했는데도 `double free detected in tcache 2`가 떴어요. 왜 그런가요?

@@ comment jungler00 +3h
`p`만 NULL이 되고, 같은 주소를 가리키던 다른 포인터(`q`나 다른 리스트의 head)는 그대로라서 그래요. 저도 frontBackSplit에서 똑같이 겪었는데, 원본 리스트의 head를 NULL로 만들어서 "이 노드는 이제 새 리스트가 소유한다"고 정리했어요.

@@ comment jungler02 +6h
결국 NULL 처리는 보조 수단이고, 핵심은 "누가 free할 책임이 있는지" 소유권을 정하는 거예요.
