import { Component, EventEmitter, Output, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { MatSelectModule } from '@angular/material/select';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatChipsModule } from '@angular/material/chips';
import { MatIconModule } from '@angular/material/icon';
import { MeetingService } from '../services/meeting.service';

@Component({
  selector: 'app-transcript-selector',
  standalone: true,
  imports: [CommonModule, MatSelectModule, MatFormFieldModule, MatChipsModule, MatIconModule],
  template: `
    <mat-form-field appearance="outline" class="full-width">
      <mat-label>Select Transcripts (Optional)</mat-label>
      <mat-select [(value)]="selectedTranscripts" multiple (selectionChange)="onSelectionChange()">
        <mat-option *ngFor="let transcript of transcripts" [value]="transcript.id">
          {{transcript.filename}} ({{transcript.date | date:'short'}})
        </mat-option>
      </mat-select>
    </mat-form-field>
    
    <mat-chip-set *ngIf="selectedTranscripts.length > 0" class="transcript-chips">
      <mat-chip *ngFor="let id of selectedTranscripts" (removed)="removeTranscript(id)">
        {{getTranscriptName(id)}}
        <button matChipRemove>
          <mat-icon>cancel</mat-icon>
        </button>
      </mat-chip>
    </mat-chip-set>
  `,
  styles: [`
    .full-width {
      width: 100%;
      margin-bottom: 8px;
    }
    .transcript-chips {
      margin-bottom: 12px;
    }
  `]
})
export class TranscriptSelectorComponent implements OnInit {
  @Output() transcriptsSelected = new EventEmitter<string[]>();
  
  transcripts: any[] = [];
  selectedTranscripts: string[] = [];

  constructor(private meetingService: MeetingService) {}

  ngOnInit(): void {
    this.loadTranscripts();
  }

  async loadTranscripts(): Promise<void> {
    try {
      this.transcripts = await this.meetingService.getRecentMeetings(100);
    } catch (error) {
      console.error('Error loading transcripts:', error);
    }
  }

  onSelectionChange(): void {
    this.transcriptsSelected.emit(this.selectedTranscripts);
  }

  removeTranscript(id: string): void {
    this.selectedTranscripts = this.selectedTranscripts.filter(t => t !== id);
    this.onSelectionChange();
  }

  getTranscriptName(id: string): string {
    const transcript = this.transcripts.find(t => t.id === id);
    return transcript ? transcript.filename : id;
  }
}
